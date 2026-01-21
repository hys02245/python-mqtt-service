from mqtt_service import PublishTemplate, SubscribeParser, TopicRegistry

def build_registry() -> TopicRegistry:
    registry = TopicRegistry()

    # --- 發送樣板 ---
    registry.register_publish(
        PublishTemplate(
            name="send_command",
            topic="uav/command",
            payload_template={"cmd": None, "ts": None},
            qos=1
        )
    )

    # --- 接收解析器 ---
    registry.register_subscribe(
        SubscribeParser(
            name="uav_status",
            topic="uav/status",
            qos=1
        )
    )

    registry.register_subscribe(
        SubscribeParser(
            name="uav_telemetry",
            topic="uav/telemetry",
            qos=0
        )
    )

    return registry