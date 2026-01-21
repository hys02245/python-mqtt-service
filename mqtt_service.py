from __future__ import annotations

import json
import logging
import copy
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple

import paho.mqtt.client as mqtt

# Paho 2.x 版本偵測與 API 相容處理
try:
    from paho.mqtt.enums import CallbackAPIVersion
    PAHO_V2 = True
except ImportError:
    PAHO_V2 = False

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("MqttService")

@dataclass(frozen=True)
class PublishTemplate:
    name: str
    topic: str
    payload_template: Dict[str, Any]
    qos: int = 1
    renderer: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None

    def render(self, params: Dict[str, Any]) -> Tuple[str, str, int]:
        if self.renderer:
            payload = self.renderer(params)
        else:
            payload = copy.deepcopy(self.payload_template)
            payload.update(params)
        return self.topic, json.dumps(payload, separators=(",", ":"), ensure_ascii=False), self.qos

@dataclass(frozen=True)
class SubscribeParser:
    name: str
    topic: str
    qos: int = 0
    parser: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None

    def parse(self, payload_json: str) -> Dict[str, Any]:
        payload = json.loads(payload_json)
        return self.parser(payload) if self.parser else payload

class TopicRegistry:
    def __init__(self):
        self.publish_templates: Dict[str, PublishTemplate] = {}
        self.subscribe_parsers: Dict[str, SubscribeParser] = {}

    def register_publish(self, template: PublishTemplate) -> None:
        self.publish_templates[template.name] = template

    def register_subscribe(self, parser: SubscribeParser) -> None:
        self.subscribe_parsers[parser.name] = parser

    def get_publish_data(self, name: str, params: Dict[str, Any]) -> Tuple[str, str, int]:
        if name not in self.publish_templates:
            raise KeyError(f"Registry: Publish name '{name}' not found.")
        return self.publish_templates[name].render(params)

    def parse_incoming(self, topic: str, payload_json: str) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
        """
        回傳 (解析器名稱, 解析後的數據)
        若找不到匹配回傳 (None, None)；若解析出錯回傳 (名稱, None)
        """
        for parser in self.subscribe_parsers.values():
            # 使用 Paho 內建匹配器，確保符合 MQTT 標準 (# 必須在最後等)
            if mqtt.topic_matches_sub(parser.topic, topic):
                try:
                    return parser.name, parser.parse(payload_json)
                except Exception as e:
                    logger.error(f"Parse Error (Topic: {topic}, Parser: {parser.name}): {e}")
                    return parser.name, None
        return None, None

class MqttService:
    def __init__(
        self, 
        host: str, 
        port: int, 
        registry: TopicRegistry, 
        protocol: int = mqtt.MQTTv5,
        client_id: str = ""
    ):
        self._host = host
        self._port = port
        self._registry = registry
        
        # 初始化 Client
        if PAHO_V2:
            self._client = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2, 
                                       client_id=client_id, protocol=protocol)
        else:
            self._client = mqtt.Client(client_id=client_id, protocol=protocol)
            
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message
        self._client.on_disconnect = self._on_disconnect
        
        self.on_data_received: Optional[Callable[[str, Dict[str, Any]], None]] = None

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        is_fail = reason_code.is_failure if hasattr(reason_code, "is_failure") else (reason_code != 0)
        if is_fail:
            logger.error(f"Connect failed: {reason_code}")
            return
        
        logger.info(f"Connected to Broker ({self._host})")
        subs = [(p.topic, p.qos) for p in self._registry.subscribe_parsers.values()]
        if subs:
            client.subscribe(subs)

    def _on_disconnect(self, client, userdata, reason_code, properties=None, **kwargs):
        logger.warning(f"Disconnected from Broker: {reason_code}")

    def _on_message(self, client, userdata, msg):
        payload_str = msg.payload.decode("utf-8", errors="replace")
        name, data = self._registry.parse_incoming(msg.topic, payload_str)
        
        if name is None:
            logger.warning(f"Unhandled Topic: {msg.topic}")
        elif data is not None:
            if self.on_data_received:
                self.on_data_received(name, data)
        else:
            # name 有值但 data 為 None，代表解析失敗，parse_incoming 內部已 log 錯誤
            pass

    def start(self):
        try:
            self._client.connect(self._host, self._port, keepalive=60)
            self._client.loop_start()
        except Exception as e:
            logger.error(f"Service start failed: {e}")

    def stop(self):
        self._client.loop_stop()
        self._client.disconnect()

    def publish(self, template_name: str, params: Dict[str, Any]) -> bool:
        """回傳是否成功發送"""
        try:
            topic, payload, qos = self._registry.get_publish_data(template_name, params)
            info = self._client.publish(topic, payload, qos=qos)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                logger.error(f"Publish failed (RC: {info.rc})")
                return False
            return True
        except Exception as e:
            logger.error(f"Publish exception: {e}")
            return False