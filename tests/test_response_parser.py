from badak_tool.services import ResponseParser


def test_parse_valid_frame():
    parser = ResponseParser()
    frame = bytes.fromhex("EB9000000101020000")
    parsed = parser.parse(frame)
    assert parsed.address == "000001"
    assert parsed.command_type == 0x01
    assert parsed.command_code == 0x02
    assert parsed.faults == []
