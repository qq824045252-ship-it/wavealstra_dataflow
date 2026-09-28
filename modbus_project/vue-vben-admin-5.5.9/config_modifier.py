import sys
import re
import os
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, 
                             QLabel, QLineEdit, QPushButton, QGroupBox, QMessageBox)

# Paths to the files
BASE_DIR = r"C:\Users\user\Desktop\modbus_project\ModbusToWeb\WebServer\vue-vben-admin-5.5.9"
VITE_CONFIG_PATH = os.path.join(BASE_DIR, "apps", "web-ele", "vite.config.mts")
API_CONFIG_PATH = os.path.join(BASE_DIR, "apps", "web-ele", "src", "api", "config.ts")

class ConfigModifier(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Vben Admin Config Modifier")
        self.setGeometry(100, 100, 400, 300)
        self.initUI()
        self.load_current_values()

    def initUI(self):
        layout = QVBoxLayout()

        # Proxy Mode Section
        proxy_group = QGroupBox("Proxy Mode (vite.config.mts)")
        proxy_layout = QVBoxLayout()
        
        proxy_ip_layout = QHBoxLayout()
        proxy_ip_layout.addWidget(QLabel("IP:"))
        self.proxy_ip_input = QLineEdit()
        proxy_ip_layout.addWidget(self.proxy_ip_input)
        
        proxy_port_layout = QHBoxLayout()
        proxy_port_layout.addWidget(QLabel("Port:"))
        self.proxy_port_input = QLineEdit()
        proxy_port_layout.addWidget(self.proxy_port_input)

        proxy_layout.addLayout(proxy_ip_layout)
        proxy_layout.addLayout(proxy_port_layout)
        
        self.save_proxy_btn = QPushButton("Save Proxy Config")
        self.save_proxy_btn.clicked.connect(self.save_proxy_config)
        proxy_layout.addWidget(self.save_proxy_btn)
        
        proxy_group.setLayout(proxy_layout)
        layout.addWidget(proxy_group)

        # Dev Mode Section
        dev_group = QGroupBox("Development Mode (src/api/config.ts)")
        dev_layout = QVBoxLayout()
        
        dev_ip_layout = QHBoxLayout()
        dev_ip_layout.addWidget(QLabel("IP:"))
        self.dev_ip_input = QLineEdit()
        dev_ip_layout.addWidget(self.dev_ip_input)
        
        dev_port_layout = QHBoxLayout()
        dev_port_layout.addWidget(QLabel("Port:"))
        self.dev_port_input = QLineEdit()
        dev_port_layout.addWidget(self.dev_port_input)

        dev_layout.addLayout(dev_ip_layout)
        dev_layout.addLayout(dev_port_layout)
        
        self.save_dev_btn = QPushButton("Save Dev Config")
        self.save_dev_btn.clicked.connect(self.save_dev_config)
        dev_layout.addWidget(self.save_dev_btn)
        
        dev_group.setLayout(dev_layout)
        layout.addWidget(dev_group)

        # Refresh Button
        self.refresh_btn = QPushButton("Refresh Values")
        self.refresh_btn.clicked.connect(self.load_current_values)
        layout.addWidget(self.refresh_btn)

        self.setLayout(layout)

    def load_current_values(self):
        # Load Proxy Config
        try:
            with open(VITE_CONFIG_PATH, 'r', encoding='utf-8') as f:
                content = f.read()
                # Search for target: 'http://IP:PORT'
                match = re.search(r"target:\s*['\"]http://([^:]+):(\d+)['\"]", content)
                if match:
                    self.proxy_ip_input.setText(match.group(1))
                    self.proxy_port_input.setText(match.group(2))
                else:
                    self.proxy_ip_input.setText("Not found")
                    self.proxy_port_input.setText("Not found")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to read vite.config.mts: {e}")

        # Load Dev Config
        try:
            with open(API_CONFIG_PATH, 'r', encoding='utf-8') as f:
                content = f.read()
                # Search for IP in the ternary operator
                # : '127.0.0.1';
                ip_match = re.search(r":\s*['\"](\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})['\"]\s*;", content)
                
                # Search for port: 8000,
                port_match = re.search(r"port:\s*(\d+)\s*,", content)
                
                if ip_match:
                    self.dev_ip_input.setText(ip_match.group(1))
                else:
                    self.dev_ip_input.setText("Not found")
                
                if port_match:
                    self.dev_port_input.setText(port_match.group(1))
                else:
                    self.dev_port_input.setText("Not found")

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to read src/api/config.ts: {e}")

    def save_proxy_config(self):
        new_ip = self.proxy_ip_input.text()
        new_port = self.proxy_port_input.text()
        
        if not new_ip or not new_port:
            QMessageBox.warning(self, "Warning", "Please enter both IP and Port")
            return

        try:
            with open(VITE_CONFIG_PATH, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Replace target: 'http://IP:PORT'
            new_target = f"target: 'http://{new_ip}:{new_port}'"
            new_content = re.sub(r"target:\s*['\"]http://[^:]+:\d+['\"]", new_target, content)
            
            with open(VITE_CONFIG_PATH, 'w', encoding='utf-8') as f:
                f.write(new_content)
                
            QMessageBox.information(self, "Success", "Proxy configuration updated!")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to update vite.config.mts: {e}")

    def save_dev_config(self):
        new_ip = self.dev_ip_input.text()
        new_port = self.dev_port_input.text()

        if not new_ip or not new_port:
            QMessageBox.warning(self, "Warning", "Please enter both IP and Port")
            return

        try:
            with open(API_CONFIG_PATH, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Replace IP
            # We look for : 'OLD_IP'; pattern used in the ternary operator
            # This is slightly fragile but matches the specific file structure observed
            new_content = re.sub(r"(:\s*['\"])\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(['\"]\s*;)", f"\\g<1>{new_ip}\\g<2>", content)
            
            # Replace Port
            new_content = re.sub(r"(port:\s*)\d+(\s*,)", f"\\g<1>{new_port}\\g<2>", new_content)
            
            with open(API_CONFIG_PATH, 'w', encoding='utf-8') as f:
                f.write(new_content)
                
            QMessageBox.information(self, "Success", "Dev configuration updated!")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to update src/api/config.ts: {e}")

if __name__ == '__main__':
    app = QApplication(sys.argv)
    ex = ConfigModifier()
    ex.show()
    sys.exit(app.exec())
