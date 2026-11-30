# Python flie to describe the song of a mp3 file
from tinytag import TinyTag
import urllib.request
from coverpy import CoverPy, NoResultsException
from PIL import Image
import pandas as pd

class Song:
    _next_id = 1
    _instances = {}

    def __init__(self, audio_stream, filename):
        self.id = Song._next_id
        Song._next_id += 1
        Song._instances[id] = self
        self.filename = filename
        self.tag = TinyTag.get(file_obj=audio_stream, filename=filename)
        self.title = self.tag.title
        self.artist = self.tag.artist
        self.album = self.tag.album
        self.release_date = self.tag.year
        self.genre = self.tag.genre
        self.bpm = None # Placeholder for BPM
        self.duration = self.tag.duration
        self.musical_key = None # Placeholder for musical key
        self.youtube_link = None # Placeholder for YouTube link
        self.cover_art_url = self.fetch_cover_art()
        self.cover_art_path = self.download_cover_art(f"./.cover_art/{self.artist} - {self.title}.jpg") if self.cover_art_url else None


    def get_metadata(self):
        metadata = {
            'title': self.tag.title,
            'artist': self.tag.artist,
            'album': self.tag.album,
            'release_date': self.tag.year,
            'genre': self.tag.genre,
            'duration': self.tag.duration,
        }
        return metadata

    def fetch_cover_art(self):
        client = CoverPy()
        search_query = f"{self.tag.artist} {self.tag.title}"

        try:
            result = client.get_cover(search_query, limit=1)
            self.cover_art_url = result.artwork(1200)
            return self.cover_art_url
        except NoResultsException:
            print("No album artwork found for this query.")
            return None

    def download_cover_art(self, output_filename):
        if self.cover_art_url:
            urllib.request.urlretrieve(self.cover_art_url, output_filename)
            return output_filename
        else:
            print("Cover art URL is not available. Please fetch cover art first.")

    @classmethod
    def get_all(cls):
        exclude = ["tag", "cover_art_url"]
        data = [
            {k: v for k, v in vars(obj).items() if k not in exclude}
            for obj in cls._instances.values()
        ]
        return pd.DataFrame(data)

    def build_table(self):
        df = self.get_all()
        table_html = df.to_html(classes="table table-striped", index=False)
        return table_html

def new_song(audio_stream, filename):
    return Song(audio_stream, filename)