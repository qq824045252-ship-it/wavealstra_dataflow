class ConversionProcessor:
    @staticmethod
    def process_value(value, reg_config, conversion_config=None):
        if not conversion_config:
            return value
        try:
            rtype = reg_config.get('type', '').upper()
            if rtype == 'BOOL':
                return ConversionProcessor.process_bool_conversion(value, conversion_config)
            elif rtype in ('STRING', 'RAW_BYTES'):
                return ConversionProcessor.process_string_conversion(value, conversion_config)
            else:
                return ConversionProcessor.process_numeric_conversion(value, conversion_config)
        except Exception as e:
            # 转换失败，返回 None（写入 NULL），不伪装为有效值
            print(f"[转换失败] 寄存器值={value}, 类型={reg_config.get('type','?')}, 错误: {e}")
            return None

    @staticmethod
    def process_numeric_conversion(value, conversion_config):
        try:
            result = float(value) if value is not None else None
        except (ValueError, TypeError) as e:
            print(f"[数值转换失败] 值={value!r}, 错误: {e}，写入NULL")
            return None
        
        if result is None:
            return None
        has_conversion = False
        
        if 'scaling' in conversion_config:
            has_conversion = True
            scaling = conversion_config['scaling']
            # 支持 'multiplier' 和 'factor' 两种字段名
            factor = scaling.get('multiplier', scaling.get('factor', 1.0))
            offset = scaling.get('offset', 0.0)
            result = result * factor + offset
        
        if 'range_limit' in conversion_config:
            has_conversion = True
            range_limit = conversion_config['range_limit']
            min_val = range_limit.get('min')
            max_val = range_limit.get('max')
            if min_val is not None and result < min_val:
                result = min_val
            if max_val is not None and result > max_val:
                result = max_val
        
        # 如果有转换配置，转为浮点数并保留3位小数
        if has_conversion:
            return round(float(result), 3)
        
        # 没有转换配置，保持原始类型
        return result

    @staticmethod
    def process_string_conversion(value, conversion_config):
        if not isinstance(value, str):
            value = "" if value is None else str(value)
        result = value
        if 'encoding_conversion' in conversion_config:
            result = ConversionProcessor._process_encoding_conversion(result, conversion_config['encoding_conversion'])
        if 'advanced' in conversion_config:
            result = ConversionProcessor._process_advanced_string(result, conversion_config['advanced'])
        if 'value_mapping' in conversion_config:
            result = ConversionProcessor._process_value_mapping(result, conversion_config['value_mapping'])
        return result

    @staticmethod
    def process_bool_conversion(value, conversion_config):
        if isinstance(value, bool):
            bool_value = value
        elif isinstance(value, (int, float)):
            bool_value = bool(value)
        else:
            try:
                bool_value = bool(int(str(value)))
            except (ValueError, TypeError) as e:
                print(f"[BOOL转换失败] 值={value!r}, 错误: {e}，写入NULL")
                return None
        if 'value_mapping' in conversion_config:
            mapping = conversion_config['value_mapping']
            str_value = str(int(bool_value))
            if str_value in mapping:
                return mapping[str_value]
            bool_str = "true" if bool_value else "false"
            if bool_str in mapping:
                return mapping[bool_str]
            if '_default' in mapping:
                return mapping['_default']
        return bool_value

    @staticmethod
    def _process_encoding_conversion(value, encoding_config):
        try:
            source_encoding = encoding_config.get('source_encoding', 'ascii')
            target_encoding = encoding_config.get('target_encoding', 'utf-8')
            if isinstance(value, str):
                encoded = value.encode(source_encoding, errors='ignore')
                decoded = encoded.decode(target_encoding, errors='ignore')
                return decoded
            elif isinstance(value, bytes):
                return value.decode(source_encoding, errors='ignore')
            else:
                return str(value)
        except (UnicodeDecodeError, AttributeError):
            return value

    @staticmethod
    def _process_advanced_string(value, advanced_config):
        result = value
        if advanced_config.get('trim_spaces', True):
            result = result.strip()
        if advanced_config.get('remove_null_chars', True):
            result = result.replace('\x00', '')
        max_length = advanced_config.get('max_length', 255)
        if max_length > 0 and len(result) > max_length:
            if advanced_config.get('truncate', True):
                result = result[:max_length]
        return result

    @staticmethod
    def _process_value_mapping(value, mapping_config):
        if value in mapping_config:
            return mapping_config[value]
        str_value = str(value).strip()
        if str_value in mapping_config:
            return mapping_config[str_value]
        if '_default' in mapping_config:
            return mapping_config['_default']
        return value
