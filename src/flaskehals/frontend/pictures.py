"""Developer picture files for the dashboard."""

from pathlib import Path

ASSETS_DIR = Path(__file__).parents[3] / "assets"
DEVELOPER_PICTURES_DIR = ASSETS_DIR / "developers"
DEFAULT_AVATAR = ASSETS_DIR / "default_avatar.svg"


def resolve_picture(picture: str | None, pictures_dir: Path | None = None) -> Path:
    """Return the developer's picture file, or the default avatar.

    ``picture`` comes from the database, so it is treated as untrusted: only a
    bare filename of an existing file inside ``pictures_dir`` is accepted.
    """
    directory = DEVELOPER_PICTURES_DIR if pictures_dir is None else pictures_dir
    if not picture or picture != Path(picture).name or picture in {".", ".."}:
        return DEFAULT_AVATAR
    candidate = directory / picture
    return candidate if candidate.is_file() else DEFAULT_AVATAR
