"""Render an experimental r5 template to stdout. Never edits the supplied template."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

TEMPLATE = 'cb42adf218c146995f03e665f330a62c3d59f14f822f051091e4c1ad2b4edc83'
PROFILES = {
    'base': (5, None, None),
    'idle20': (5, 20, None),
    'telemetry20': (5, None, 20),
    'idle20-32': (32, 20, None),
    'idle20-128': (128, 20, None),
    'general-128': (128, 5, None),
    'telemetry20-128': (128, 5, 20),
    'telemetry17-128': (128, 5, 17),
}


def render(template, name):
    if sha256(template).hexdigest() != TEMPLATE:
        raise ValueError('unexpected r5 template')
    limit, idle, telemetry = PROFILES[name]
    if name == 'base':
        return template
    directive = 'server.max-keep-alive-requests = '
    marker = '$HTTP["url"] == "/api/telemetry" {\n'
    s = template.decode('utf-8')
    if s.count(marker) != 1 or s.count(directive) != 1 or 'max-keep-alive-idle' in s:
        raise ValueError('unexpected directive layout')
    block = directive + str(limit)
    if idle is not None:
        block += f'\nserver.max-keep-alive-idle = {idle}'
    s = s.replace(directive+'5\n', block+'\n')
    if telemetry:
        s = s.replace(marker, marker+f'    server.max-keep-alive-idle = {telemetry}\n')
    return s.encode('utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', choices=PROFILES)
    parser.add_argument('template', type=Path)
    args = parser.parse_args()
    sys.stdout.buffer.write(render(args.template.read_bytes(), args.profile))
