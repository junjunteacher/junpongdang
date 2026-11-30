"""UI와 무관한 변환/압축 엔진."""


class ConversionError(Exception):
    """사용자에게 그대로 보여줄 수 있는 메시지를 가진 변환 오류."""
