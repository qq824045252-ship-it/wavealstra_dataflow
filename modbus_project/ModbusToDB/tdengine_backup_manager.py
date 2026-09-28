import json
import logging
import os
import posixpath
import re
import shlex
import socket
import time
from pathlib import Path

try:
    import paramiko
    logging.getLogger("paramiko.transport").setLevel(logging.CRITICAL)
except ImportError:
    paramiko = None


class TDengineBackupError(RuntimeError):
    pass


class TDengineBackupManager:
    def __init__(self, ssh_config: dict, db_config: dict, local_app_dir: str, progress_callback=None):
        self.ssh_config = ssh_config or {}
        self.db_config = db_config or {}
        self.local_app_dir = Path(local_app_dir)
        self.remote_backup_dir = self.ssh_config.get("remote_backup_dir", "~/tdengine_backups")
        self._client = None
        self.progress_callback = progress_callback

    def _progress(self, message: str):
        if self.progress_callback:
            try:
                self.progress_callback(message)
            except Exception:
                pass

    def _shell_path(self, path: str) -> str:
        if path.startswith("~"):
            return "$HOME" + shlex.quote(path[1:])
        return shlex.quote(path)

    def connect(self):
        if paramiko is None:
            raise TDengineBackupError("缺少 paramiko 依赖，请先安装 paramiko 后再使用 SSH 备份功能")
        host = self.ssh_config.get("host")
        user = self.ssh_config.get("user")
        if not host or not user:
            raise TDengineBackupError("请填写 Ubuntu SSH 主机和用户名")
        port = int(self.ssh_config.get("port", 22))
        timeout = int(self.ssh_config.get("timeout", 10))
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        kwargs = {
            "hostname": host,
            "port": port,
            "username": user,
            "timeout": timeout,
            "banner_timeout": timeout,
            "auth_timeout": timeout,
        }
        key_file = self.ssh_config.get("key_file")
        password = self.ssh_config.get("password")
        if key_file:
            kwargs["key_filename"] = key_file
        if password:
            kwargs["password"] = password
        try:
            client.connect(**kwargs)
            self._client = client
            return client
        except socket.timeout:
            client.close()
            raise TDengineBackupError(
                f"SSH 连接超时: {host}:{port}。请检查 Ubuntu 虚拟机是否已启动、IP/端口是否正确，以及 ssh 服务是否运行"
            )
        except Exception as e:
            client.close()
            error_text = str(e) or e.__class__.__name__
            if paramiko is not None and isinstance(e, paramiko.ssh_exception.SSHException):
                if "Error reading SSH protocol banner" in error_text:
                    raise TDengineBackupError(
                        f"SSH 服务无响应或端口不是 SSH: {host}:{port}。请确认端口为 22/SSH，且 Ubuntu 中 openssh-server 正常运行"
                    ) from None
                raise TDengineBackupError(f"SSH 协议错误: {error_text}") from None
            if paramiko is not None and isinstance(e, paramiko.ssh_exception.AuthenticationException):
                raise TDengineBackupError("SSH 认证失败，请检查用户名、密码或私钥配置") from None
            if paramiko is not None and isinstance(e, paramiko.ssh_exception.NoValidConnectionsError):
                raise TDengineBackupError(
                    f"无法连接 SSH: {host}:{port}。请检查 IP、端口、防火墙和 Ubuntu ssh 服务状态"
                ) from None
            raise TDengineBackupError(f"SSH 连接失败: {error_text}") from None

    def close(self):
        if self._client:
            self._client.close()
            self._client = None

    def run_command(self, command: str, timeout: int = 60, idle_timeout: int = None):
        client = self._client or self.connect()
        redacted_command = self._redact_command(command)
        self._progress(f"执行远程命令: {redacted_command}")
        stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
        channel = stdout.channel
        out_chunks = []
        err_chunks = []
        deadline = time.time() + timeout
        next_heartbeat = time.time() + 10
        last_data_time = time.time()
        exit_code = None
        _idle = idle_timeout if idle_timeout is not None else int(self.ssh_config.get("idle_timeout", 120))
        while True:
            data_received = False
            if channel.recv_ready():
                chunk = channel.recv(4096).decode("utf-8", errors="replace")
                out_chunks.append(chunk)
                if chunk.strip():
                    self._progress(chunk.strip())
                    data_received = True
            if channel.recv_stderr_ready():
                chunk = channel.recv_stderr(4096).decode("utf-8", errors="replace")
                err_chunks.append(chunk)
                stripped = chunk.strip()
                if stripped and "Cannot get the attribution of the terminal" not in stripped:
                    self._progress(stripped)
                    data_received = True
            if data_received:
                last_data_time = time.time()
            if channel.exit_status_ready():
                exit_code = channel.recv_exit_status()
                while channel.recv_ready():
                    chunk = channel.recv(4096).decode("utf-8", errors="replace")
                    out_chunks.append(chunk)
                    if chunk.strip():
                        self._progress(chunk.strip())
                while channel.recv_stderr_ready():
                    chunk = channel.recv_stderr(4096).decode("utf-8", errors="replace")
                    err_chunks.append(chunk)
                    if chunk.strip():
                        self._progress(chunk.strip())
                break
            if time.time() > deadline:
                channel.close()
                err_chunks.append(f"\n命令执行超过总超时 {timeout} 秒，已终止")
                self._progress(f"命令执行超过总超时 {timeout} 秒，已终止")
                exit_code = -1
                break
            if _idle > 0 and time.time() - last_data_time > _idle:
                channel.close()
                err_chunks.append(f"\n命令已闲置 {_idle} 秒无输出，已自动终止")
                self._progress(f"命令已闲置 {_idle} 秒无输出，已自动终止")
                exit_code = -1
                break
            if time.time() >= next_heartbeat:
                self._progress("远程命令仍在执行中，请等待...")
                next_heartbeat = time.time() + 10
            time.sleep(0.2)
        out = "".join(out_chunks)
        err = "".join(err_chunks)
        return {
            "command": redacted_command,
            "exit_code": exit_code,
            "stdout": out,
            "stderr": err,
            "ok": exit_code == 0,
        }

    def _redact_command(self, command: str):
        db_password = str(self.db_config.get("password", ""))
        if db_password:
            command = command.replace(db_password, "******")
        ssh_password = str(self.ssh_config.get("password", ""))
        if ssh_password:
            command = command.replace(ssh_password, "******")
        return command

    def _validate_database_name(self, database: str):
        if not database or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", database):
            raise TDengineBackupError("恢复目标数据库名无效，只允许字母、数字、下划线，且不能以数字开头")

    def test_ssh(self):
        return self.run_command("echo SSH_OK && uname -a", timeout=15)

    def check_taosdump(self):
        return self.run_command("command -v taosdump && taosdump --help | head -n 5", timeout=20)

    def check_service_status(self):
        return self.run_command("systemctl status taosd --no-pager || true", timeout=20)

    def check_disk_space(self):
        return self.run_command("df -h", timeout=20)

    def tail_taosd_logs(self, lines: int = 100):
        safe_lines = max(20, min(int(lines), 500))
        return self.run_command(f"journalctl -u taosd -n {safe_lines} --no-pager || true", timeout=30)

    def diagnose_all(self):
        """合并诊断：SSH → taosdump → 服务状态 → 日志尾巴"""
        results = []
        steps = [
            ("SSH 连通性", "echo SSH_OK && uname -a", 15),
            ("taosdump 检测", "command -v taosdump && taosdump --help | head -n 5", 20),
            ("taosd 服务状态", "systemctl status taosd --no-pager || true", 20),
            ("taosd 日志(最近30行)", "journalctl -u taosd -n 30 --no-pager || true", 30),
        ]
        for label, cmd, tmo in steps:
            self._progress(f"【{label}】")
            r = self.run_command(cmd, timeout=tmo)
            results.append({**r, "step": label})
            if r.get("error"):
                self._progress(f"  └─ 失败: {r['error']}")
                break
        summary_ok = all(r.get("ok") for r in results)
        combined_out = "\n".join(
            f"===== {r['step']} =====\n{r.get('stdout','').strip()}"
            for r in results if r.get("stdout")
        )
        combined_err = "\n".join(
            f"===== {r['step']} =====\n{r.get('stderr','').strip()}"
            for r in results if r.get("stderr")
        )
        return {"ok": summary_ok, "stdout": combined_out, "stderr": combined_err}

    def restart_taosd(self):
        ssh_password = self.ssh_config.get("password", "")
        if ssh_password:
            encoded = ssh_password.replace("\\", "\\\\").replace("'", "'\\''")
            cmd = (
                f"printf '%s\\n' '{encoded}' | sudo -S systemctl restart taosd && "
                f"sleep 2 && "
                f"systemctl is-active taosd"
            )
        else:
            cmd = "sudo systemctl restart taosd"
        return self.run_command(cmd, timeout=60)

    def force_format(self):
        """强制格式化：清理所有 taosd 数据并重新初始化（高危操作）"""
        ssh_password = self.ssh_config.get("password", "")
        if ssh_password:
            encoded = ssh_password.replace("\\", "\\\\").replace("'", "'\\''")
            pw = f"printf '%s\\n' '{encoded}' | sudo -S "
        else:
            pw = "sudo "
        db_user = self.db_config.get("user", "root")
        db_password = self.db_config.get("password", "CHANGE_ME")
        database = self.db_config.get("database", "modbusdb")
        cmd = (
            f"{pw}systemctl reset-failed taosd 2>/dev/null || true; "
            f"{pw}systemctl stop taosd; "
            f"{pw}pkill -9 taosd 2>/dev/null || true; "
            f"{pw}rm -rf /var/lib/taos/*; "
            f"{pw}rm -rf /var/log/taos/*; "
            f"{pw}mkdir -p /var/lib/taos /var/log/taos; "
            f"{pw}chown -R root:root /var/lib/taos /var/log/taos 2>/dev/null || true; "
            f"{pw}systemctl start taosd; "
            f"sleep 5; "
            f"if systemctl is-active taosd >/dev/null 2>&1; then "
            f"  echo 'taosd started OK'; "
            f"  taos -u {shlex.quote(str(db_user))} "
            f"  -p{shlex.quote(str(db_password))} "
            f"  -s {shlex.quote('CREATE DATABASE IF NOT EXISTS ' + database)}; "
            f"else "
            f"  echo 'taosd start FAILED'; "
            f"  systemctl status taosd --no-pager; "
            f"  journalctl -xeu taosd.service -n 20 --no-pager; "
            f"  exit 1; "
            f"fi"
        )
        return self.run_command(cmd, timeout=120)

    def resolve_remote_backup_base(self):
        base_expr = self._shell_path(self.remote_backup_dir.rstrip("/"))
        result = self.run_command(f"mkdir -p {base_expr} && cd {base_expr} && pwd", timeout=20)
        if not result.get("ok") or not result.get("stdout"):
            raise TDengineBackupError(result.get("stderr") or "无法创建或解析远程备份目录")
        return result["stdout"].strip().splitlines()[-1]

    def list_backups(self):
        """列出远程备份目录下的所有备份，返回 [(名称, 日期字符串), ...]"""
        base_expr = self._shell_path(self.remote_backup_dir.rstrip("/"))
        database = self.db_config.get("database", "modbusdb")
        cmd = f"ls -1d {base_expr}/{database}_* 2>/dev/null || true"
        result = self.run_command(cmd, timeout=30)
        backups = []
        if result.get("ok") and result.get("stdout"):
            for line in result["stdout"].strip().splitlines():
                name = os.path.basename(line.strip().rstrip("/"))
                # 从名称 modbusdb_YYYYMMDD_HHMMSS 解析时间
                date_str = self._parse_backup_name_time(name)
                backups.append((name, date_str))
        # 按名称倒序排列（最新的在前）
        backups.sort(key=lambda x: x[0], reverse=True)
        return backups

    @staticmethod
    def _parse_backup_name_time(name: str) -> str:
        """从备份目录名解析时间，如 modbusdb_20260507_214037 → 2026-05-07 21:40:37"""
        try:
            parts = name.split("_")
            if len(parts) >= 3:
                date_part = parts[-2]  # YYYYMMDD
                time_part = parts[-1]  # HHMMSS
                if len(date_part) == 8 and len(time_part) == 6:
                    return (
                        f"{date_part[:4]}-{date_part[4:6]}-{date_part[6:8]} "
                        f"{time_part[:2]}:{time_part[2:4]}:{time_part[4:6]}"
                    )
        except Exception:
            pass
        return "unknown"

    def build_backup_command(self):
        database = self.db_config.get("database", "modbusdb")
        db_user = self.db_config.get("user", "root")
        db_password = self.db_config.get("password", "CHANGE_ME")
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        backup_name = f"{database}_{timestamp}"
        remote_base = self.resolve_remote_backup_base()
        remote_dir = posixpath.join(remote_base, backup_name)
        dump_cmd = (
            "taosdump "
            f"-u {shlex.quote(str(db_user))} "
            f"-p{shlex.quote(str(db_password))} "
            f"--databases {shlex.quote(str(database))} "
            f"-o {shlex.quote(remote_dir)}"
        )
        meta_cmd = (
            "printf %s "
            f"{shlex.quote(json.dumps({'database': database, 'created_at': timestamp}, ensure_ascii=False))} "
            f"> {shlex.quote(posixpath.join(remote_dir, 'backup_meta.json'))}"
        )
        return backup_name, remote_dir, dump_cmd, meta_cmd

    def upload_config_files(self, remote_dir: str):
        candidates = [
            self.local_app_dir / "modbus_config.json",
            self.local_app_dir / "local_modbus_config.json",
            self.local_app_dir / "modbus_collector" / "batch_state.json",
        ]
        uploaded = []
        client = self._client or self.connect()
        sftp = client.open_sftp()
        try:
            for path in candidates:
                if not path.exists():
                    continue
                remote_path = posixpath.join(remote_dir, path.name)
                sftp.put(str(path), remote_path)
                uploaded.append(path.name)
        finally:
            sftp.close()
        return uploaded

    def backup_database(self):
        self._progress("准备解析远程备份目录")
        backup_name, remote_dir, dump_cmd, meta_cmd = self.build_backup_command()
        self._progress(f"备份目录: {remote_dir}")
        mkdir_result = self.run_command(f"mkdir -p {shlex.quote(remote_dir)}", timeout=30)
        if not mkdir_result.get("ok"):
            mkdir_result.update({"backup_name": backup_name, "remote_dir": remote_dir})
            return mkdir_result

        # 备份前刷盘，减少数据不一致
        database = self.db_config.get("database", "modbusdb")
        db_user = self.db_config.get("user", "root")
        db_password = self.db_config.get("password", "CHANGE_ME")
        flush_cmd = (
            f"taos -u {shlex.quote(str(db_user))} "
            f"-p{shlex.quote(str(db_password))} "
            f"-s {shlex.quote('FLUSH DATABASE ' + database)}"
        )
        self._progress("备份前刷盘 (FLUSH DATABASE)...")
        flush_result = self.run_command(flush_cmd, timeout=60)
        if not flush_result.get("ok"):
            self._progress(f"刷盘警告: {flush_result.get('stderr', '未知错误')}，继续备份...")

        self._progress("开始执行 taosdump 备份，请等待...")
        # idle_timeout=0 禁用空闲超时，防止大数据量备份被误杀；总超时 7200 秒（2小时）
        result = self.run_command(
            dump_cmd,
            timeout=int(self.ssh_config.get("backup_timeout", 7200)),
            idle_timeout=0,
        )
        uploaded = []
        if result.get("ok"):
            self._progress("写入备份元数据")
            meta_result = self.run_command(meta_cmd, timeout=30)
            if not meta_result.get("ok"):
                meta_result.update({"backup_name": backup_name, "remote_dir": remote_dir})
                return meta_result
            self._progress("数据库备份完成，开始上传本地配置文件")
            uploaded = self.upload_config_files(remote_dir)
            self._progress("本地配置文件上传完成")
        result.update({"backup_name": backup_name, "remote_dir": remote_dir})
        result["uploaded_config_files"] = uploaded
        return result

    def find_latest_backup(self):
        """自动查找最新备份目录"""
        base_expr = self._shell_path(self.remote_backup_dir.rstrip("/"))
        result = self.run_command(f"ls -1dt {base_expr}/*/ 2>/dev/null | head -1", timeout=15)
        if not result.get("ok") or not result.get("stdout"):
            raise TDengineBackupError("未找到任何备份目录，请先执行备份")
        latest = result["stdout"].strip().splitlines()[0].rstrip("/")
        self._progress(f"自动选择最新备份: {latest}")
        return latest

    def _db_exists(self, database: str) -> bool:
        """检查远程数据库是否存在"""
        self._validate_database_name(database)
        db_user = self.db_config.get("user", "root")
        db_password = self.db_config.get("password", "CHANGE_ME")
        sql = f"SELECT name FROM information_schema.ins_databases WHERE name='{database}'"
        cmd = (
            f"taos -u {shlex.quote(str(db_user))} "
            f"-p{shlex.quote(str(db_password))} "
            f"-s {shlex.quote(sql)} "
            f"2>/dev/null | grep -q -- {shlex.quote(database)}"
        )
        result = self.run_command(cmd, timeout=10)
        exists = result.get("ok", False) and result.get("exit_code") == 0
        self._progress(f"数据库 '{database}' 存在检查: {'存在' if exists else '不存在'}")
        return exists

    def restore_backup(self, remote_backup_dir: str = None, target_database: str = None, force_drop: bool = False):
        source_database = self.db_config.get("database", "modbusdb")
        self._validate_database_name(source_database)
        if not remote_backup_dir:
            remote_backup_dir = self.find_latest_backup()

        if not target_database:
            target_database = source_database
            self._progress(f"未指定恢复目标库，使用源库名: {source_database}")

        self._validate_database_name(target_database)
        if target_database != source_database:
            raise TDengineBackupError(
                "当前 taosdump 恢复路径不支持重命名恢复；"
                f"备份会恢复为原库名 '{source_database}'。请使用相同库名，或先在测试环境手动迁移。"
            )

        self._progress(f"远程备份目录: {remote_backup_dir}")
        self._progress(f"恢复目标库: {target_database}")
        db_user = self.db_config.get("user", "root")
        db_password = self.db_config.get("password", "CHANGE_ME")
        restore_dir = shlex.quote(remote_backup_dir)

        # 如果目标库已存在，默认拒绝覆盖，避免误删生产库
        if self._db_exists(target_database):
            if not force_drop:
                raise TDengineBackupError(
                    f"目标库 '{target_database}' 已存在，已拒绝覆盖恢复。"
                    "如确认要覆盖，请显式传入 force_drop=True。"
                )
            drop_cmd = (
                f"taos -u {shlex.quote(str(db_user))} "
                f"-p{shlex.quote(str(db_password))} "
                f"-s {shlex.quote('DROP DATABASE IF EXISTS ' + target_database)}"
            )
            self._progress(f"删除现有库 '{target_database}'")
            drop_result = self.run_command(drop_cmd, timeout=30)
            if not drop_result.get("ok"):
                raise TDengineBackupError(f"删除现有库失败: {drop_result.get('stderr', '')}")

        # 恢复备份目录中的原始数据库；覆盖已有库必须显式 force_drop=True
        command = (
            f"taosdump -u {shlex.quote(str(db_user))} "
            f"-p{shlex.quote(str(db_password))} "
            f"-i {restore_dir}"
        )

        result = self.run_command(command, timeout=int(self.ssh_config.get("restore_timeout", 3600)))
        result["command"] = self._redact_command(result.get("command", ""))
        result.update({"remote_dir": remote_backup_dir, "target_database": target_database})
        return result
