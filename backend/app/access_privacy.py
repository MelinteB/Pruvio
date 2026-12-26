"""Limit application server access logs to endpoint categories and status."""
import logging


def _category(target):
    path = str(target).partition('?')[0]
    if path in ('/health', '/ready', '/', '/api/v1/receipts/upload', '/api/v1/stripe/webhook'):
        return path
    for prefix in ('/api/v1/live/', '/api/v1/auth/', '/api/v1/commerce/', '/api/v1/receipts/',
                   '/api/v1/', '/business/', '/assets/'):
        if path.startswith(prefix):
            return prefix + '[redacted]'
    return '/[redacted]'


class PrivateAccess(logging.Filter):
    def filter(self, record):
        args = record.args
        if record.name == 'uvicorn.access':
            if not isinstance(args, tuple) or len(args) != 5:
                return False
            _, method, target, version, status = args
            record.args = ('client', method, _category(target), version, status)
        elif 'WebSocket %s' in str(record.msg):
            if not isinstance(args, tuple) or len(args) < 2:
                return False
            record.args = ('client', _category(args[1]), *args[2:])
        return True


def install_private_access_logs():
    for name in ('uvicorn.access', 'uvicorn.error'):
        logger = logging.getLogger(name)
        if not any(isinstance(item, PrivateAccess) for item in logger.filters):
            logger.addFilter(PrivateAccess())
