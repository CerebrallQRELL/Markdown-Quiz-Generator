"""Import one offline legacy vault into an unused Docker study directory."""
from argparse import ArgumentParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .notes.parser import digest


def import_vault(source, data, vault_key):
    if not vault_key.strip():
        raise ValueError('Supply the vaultKey from Obsidian plugin settings.')
    source = Path(source)
    if not any((source / name).is_file() for name in ('terms.json', 'code_quizzes.json')):
        raise ValueError('Select the legacy directory containing terms.json or code_quizzes.json.')
    parent = Path(data) / 'vaults'
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / digest(vault_key)
    if target.exists():
        raise FileExistsError('Destination vault exists. Import before connecting or syncing this vault.')
    with TemporaryDirectory(dir=parent) as temp:
        stage = Path(temp) / 'vault'
        stage.mkdir()
        for path in source.glob('*.json'):
            if path.is_symlink() or not path.is_file():
                raise ValueError('Expected regular JSON files in the backup.')
            content = path.read_bytes()
            json.loads(content)
            (stage / path.name).write_bytes(content)
        stage.rename(target)
    return target


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('vault_key')
    parser.add_argument('--source', default='/legacy')
    parser.add_argument('--data', default='/data')
    args = parser.parse_args()
    print(import_vault(args.source, args.data, args.vault_key))
