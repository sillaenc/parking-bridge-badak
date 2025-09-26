from badak_tool.services import CommandBuilder, CommandTemplate, TransportType


def test_build_rs485_frame():
    builder = CommandBuilder()
    template = CommandTemplate("test", command_type=0x01, command_code=0x02)
    builder.register_templates([template])

    frame = builder.build_from_template("test", TransportType.RS485, address="000001")
    assert frame.startswith(bytes.fromhex("EB90"))
    assert frame[3:6] == bytes.fromhex("000001")
    assert frame[6] == 0x01
    assert frame[7] == 0x02


def test_manual_hex_build():
    builder = CommandBuilder()
    data = builder.build_manual("EB 90 00")
    assert data == bytes.fromhex("EB9000")
