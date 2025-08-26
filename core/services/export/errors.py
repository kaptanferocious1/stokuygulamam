class ExportError(Exception):
    """Dışa aktarım hataları için özel istisna tipimiz."""
    pass


class MissingDependencyError(ExportError):
    """Gerekli üçüncü parti kütüphane yüklü değilse fırlatılır."""
    pass


class InvalidInputError(ExportError):
    """Hatalı/Boş giriş verisi verildiğinde fırlatılır."""
    pass
