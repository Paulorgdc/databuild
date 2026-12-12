"""Protect private Excel inputs and read them in memory for the pipeline."""
from __future__ import annotations

import argparse
import hashlib
import io
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


ENCRYPTED_SUFFIX = ".xlsx.enc"
_HEADER = b"DATABUILD-XLSX\x01"
_NONCE_BYTES = 12
_KEY_BYTES = 32
_ROOT = Path(__file__).resolve().parents[1]


class MeasurementError(RuntimeError):
    """A safe error to show in CLI or Airflow logs."""


def key_path() -> Path:
    setting = os.environ.get("DATABUILD_MEASUREMENT_KEY_FILE")
    if setting:
        path = Path(setting).expanduser()
    elif os.name == "nt":
        folder = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        path = folder / "DataBuild" / "measurement.key"
    else:
        folder = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        path = folder / "databuild" / "measurement.key"
    path = path.resolve()
    if path.is_relative_to(_ROOT):
        raise MeasurementError("A chave de medição precisa ficar fora do repositório.")
    return path


def _key() -> bytes:
    try:
        key = key_path().read_bytes()
    except OSError:
        raise MeasurementError("Chave de medição indisponível. Configure DATABUILD_MEASUREMENT_KEY_FILE.") from None
    if len(key) != _KEY_BYTES:
        raise MeasurementError("Formato inválido para a chave de medição.")
    return key


def _aad(path: Path) -> bytes:
    return _HEADER + b"\0" + path.name.encode("utf-8")


def read(path: Path) -> bytes:
    """Return the original workbook bytes, including for legacy local XLSX files."""
    content = path.read_bytes()
    if not path.name.endswith(ENCRYPTED_SUFFIX):
        return content
    prefix = len(_HEADER)
    end = prefix + _NONCE_BYTES
    if not content.startswith(_HEADER) or len(content) < end + 16:
        raise MeasurementError("Formato inválido para a medição criptografada.")
    try:
        return AESGCM(_key()).decrypt(content[prefix:end], content[end:], _aad(path))
    except InvalidTag:
        raise MeasurementError("A medição não pôde ser autenticada. Confira a chave e o nome do arquivo.") from None


def sha256(path: Path) -> str:
    """Hash the original workbook bytes, independently of how the file is stored."""
    return hashlib.sha256(read(path)).hexdigest()


def _publish(path: Path, content: bytes) -> None:
    # Keep an existing key or encrypted workbook intact even on retries.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def generate_key() -> None:
    path = key_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    _publish(path, AESGCM.generate_key(bit_length=256))


def seal(source: Path, output: Path) -> None:
    if source.suffix.lower() != ".xlsx" or not re.fullmatch(r"MED \d{2,}\.xlsx\.enc", output.name):
        raise MeasurementError("Use um XLSX como origem e o padrão MED 01.xlsx.enc como destino.")
    original = source.read_bytes()
    if not zipfile.is_zipfile(io.BytesIO(original)):
        raise MeasurementError("O arquivo de origem não é um XLSX válido.")
    key = _key()
    nonce = os.urandom(_NONCE_BYTES)
    encrypted = AESGCM(key).encrypt(nonce, original, _aad(output))
    _publish(output, _HEADER + nonce + encrypted)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("keygen")
    encrypt = commands.add_parser("encrypt")
    encrypt.add_argument("source", type=Path)
    encrypt.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "keygen":
            generate_key()
            print("Chave criada localmente.")
        else:
            seal(args.source, args.output)
            print(f"Medição criptografada: {args.output.name}")
        return 0
    except FileExistsError:
        print("O destino já existe. O arquivo existente foi preservado.", file=sys.stderr)
    except MeasurementError as exc:
        print(str(exc), file=sys.stderr)
    except OSError:
        print("Não foi possível acessar a origem, o destino ou a chave.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
