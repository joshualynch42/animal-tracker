class CollectorError(Exception):
    pass


class CollectorAuthError(CollectorError):
    pass


class CollectorHttpError(CollectorError):
    pass
