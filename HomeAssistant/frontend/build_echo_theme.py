"""Combine the installed Frosted Glass theme with the Echo layout variables.

Run inside Home Assistant after installing/updating Frosted Glass through HACS:
  python /tmp/build_echo_theme.py
Then call frontend.reload_themes. No dashboard or per-device edits are needed.
"""
import argparse
from pathlib import Path
import shutil
import yaml

parser = argparse.ArgumentParser()
parser.add_argument('--style', choices=('frosted', 'ios'), default='frosted')
parser.add_argument('--background', choices=('dark-blue', 'blue-red'), default='blue-red')
args = parser.parse_args()
root = Path('/config/themes')
if args.style == 'ios':
    source = root / 'ios-themes' / 'ios-themes.yaml'
    themes = yaml.safe_load(source.read_text())
    theme = {'modes': {mode: themes[f'ios-{mode}-mode-{args.background}']
                       for mode in ('light', 'dark')}}
    for name, values in theme['modes'].items():
        declarations = values.pop('modes', {})
        values.update(declarations.get(name, {}))
    # Serve the bundled background locally, without a CDN dependency.
    image = f'homekit-bg-{args.background}.jpg'
    destination_dir = Path('/config/www/ios-themes')
    destination_dir.mkdir(exist_ok=True)
    shutil.copy2(source.parent / image, destination_dir / image)
    for mode in theme['modes'].values():
        mode['background-image'] = f"center / cover no-repeat fixed url('/local/ios-themes/{image}')"
else:
    source = root / 'Frosted Glass' / 'Frosted Glass.yaml'
    theme = yaml.safe_load(source.read_text())['Frosted Glass']
theme.update({
    'ha-view-sections-column-gap': '8px',
    'ha-view-sections-row-gap': '8px',
    'ha-view-sections-column-max-width': '750px',
})
destination = root / 'echo_show_compact.yaml'
destination.write_text(
    f'# Generated from HACS {args.style}; retain compact Echo layout.\n'
    '# Regenerate with HomeAssistant/frontend/build_echo_theme.py after updates.\n'
    + yaml.safe_dump({'echo_show_compact': theme}, sort_keys=False, allow_unicode=True))
print(f'Built echo_show_compact from {args.style} with original Echo spacing')
