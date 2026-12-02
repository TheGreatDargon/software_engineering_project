"""Import music-file metadata into the MySQL ``songs`` table."""

# HOW TO RUN
# python -m music_suggester_api.import_music path_to_your_music_folder

import argparse
from datetime import date
from pathlib import Path

from tinytag import TinyTag

from .db import get_db_connection


AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".m4a"}


def parse_release_date(year):
    """Convert a tag year such as ``2024`` to a MySQL-compatible date."""
    if not year:
        return None

    try:
        return date(int(str(year)[:4]), 1, 1)
    except (TypeError, ValueError):
        return None


def import_folder(folder):
    """Import supported audio files below *folder* and return import counts."""
    folder = Path(folder).expanduser().resolve()
    if not folder.is_dir():
        raise NotADirectoryError(f"Music folder does not exist: {folder}")

    connection = get_db_connection()
    cursor = connection.cursor()
    imported = 0
    skipped = 0
    failed = 0

    try:
        for file_path in sorted(folder.rglob("*")):
            if not file_path.is_file() or file_path.suffix.lower() not in AUDIO_EXTENSIONS:
                continue

            try:
                tag = TinyTag.get(str(file_path))
                title = tag.title or file_path.stem
                artist = tag.artist or "Unknown Artist"
                album = tag.album
                release_date = parse_release_date(tag.year)
                genre = tag.genre
                duration_seconds = round(tag.duration) if tag.duration else None

                # The schema has no unique constraint, so check first to make
                # rerunning the importer safe for the same song metadata.
                cursor.execute(
                    """
                    SELECT song_id
                    FROM songs
                    WHERE title = %s
                      AND artist = %s
                      AND album <=> %s
                    LIMIT 1
                    """,
                    (title, artist, album),
                )
                if cursor.fetchone() is not None:
                    skipped += 1
                    print(f"Skipped existing song: {artist} - {title}")
                    continue

                cursor.execute(
                    """
                    INSERT INTO songs
                        (title, artist, album, release_date, genre, duration_seconds)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        title,
                        artist,
                        album,
                        release_date,
                        genre,
                        duration_seconds,
                    ),
                )
                imported += 1
                print(f"Imported: {artist} - {title}")
            except Exception as error:
                failed += 1
                print(f"Could not import {file_path}: {error}")

        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()

    return imported, skipped, failed


def main():
    parser = argparse.ArgumentParser(
        description="Import audio-file metadata into the MySQL songs table."
    )
    parser.add_argument("folder", type=Path, help="Folder containing music files")
    args = parser.parse_args()

    imported, skipped, failed = import_folder(args.folder)
    print(
        f"Finished: {imported} imported, {skipped} already existed, "
        f"{failed} failed."
    )


if __name__ == "__main__":
    main()
