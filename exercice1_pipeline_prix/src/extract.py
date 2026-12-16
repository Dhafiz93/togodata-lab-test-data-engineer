import csv
import hashlib
import io
import logging

from pathlib import Path
from charset_normalizer import from_bytes


logger = logging.getLogger(__name__)


def calculate_fingerprint(content: bytes) -> str:
    """Calcule l'empreinte SHA256 du contenu."""

    return hashlib.sha256(content).hexdigest()


def decode_content(content: bytes):
    """Decode le contenu d'un fichier CSV."""

    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return content.decode(encoding), encoding

        except UnicodeDecodeError:
            continue

    result = from_bytes(content).best()

    if result is None:
        raise ValueError(
            "Impossible de determiner l'encodage."
        )

    return str(result), result.encoding


def detect_delimiter(content: str) -> str:
    """Detecte le separateur du fichier CSV."""

    sample = content[:8192]

    try:
        dialect = csv.Sniffer().sniff(
            sample,
            delimiters=",;\t"
        )

        return dialect.delimiter

    except csv.Error as error:
        raise ValueError(
            "Separateur CSV non reconnu."
        ) from error


def read_csv(file_path: Path) -> dict:
    """Extrait les donnees et metadonnees d'un CSV."""

    file_path = Path(file_path)

    raw_content = file_path.read_bytes()

    fingerprint = calculate_fingerprint(raw_content)

    content, encoding = decode_content(raw_content)

    delimiter = detect_delimiter(content)

    stream = io.StringIO(content, newline="")

    reader = csv.DictReader(
        stream,
        delimiter=delimiter,
        strict=True
    )

    if not reader.fieldnames:
        raise ValueError(
            f"En-tete CSV absent : {file_path.name}"
        )

    rows = []

    while True:
        numero_ligne = reader.line_num + 1

        try:
            row = next(reader)
        except StopIteration:
            break

        rows.append({
            "numero_ligne": numero_ligne,
            "ligne_brute": row,
        })

    logger.info(
        "Extraction fichier=%s encodage=%s "
        "separateur=%r lignes=%d",
        file_path.name,
        encoding,
        delimiter,
        len(rows),
    )

    return {
        "nom_fichier": file_path.name,
        "empreinte": fingerprint,
        "encodage": encoding,
        "separateur": delimiter,
        "colonnes": reader.fieldnames,
        "lignes": rows,
    }


def discover_files(inbox_dir: Path) -> list:
    """Liste les fichiers CSV disponibles."""

    inbox_dir = Path(inbox_dir)

    if not inbox_dir.is_dir():
        raise FileNotFoundError(
            f"Repertoire introuvable : {inbox_dir}"
        )

    return sorted(inbox_dir.glob("*.csv"))