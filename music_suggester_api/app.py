import os
import io
import mysql.connector
import FFT
import numpy as np
import math
import tempfile
from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from secrets import compare_digest, token_urlsafe
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, abort, flash
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from db import get_db_connection
import song as s

def create_app(test_config=None):
    # create and configure the api
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY='dev',
        DATABASE=os.path.join(app.instance_path, 'flaskr.sqlite'),
    )

    if test_config is None:
        # load the instance config, if it exists, when not testing
        app.config.from_pyfile('config.py', silent=True)
    else:
        # load the test config if passed in
        app.config.from_mapping(test_config)

    # ensure the instance folder exists
    os.makedirs(app.instance_path, exist_ok=True)

    @app.route("/")
    def index():
        return redirect(url_for("home"))

    def load_library():
        db = get_db_connection()
        try:
            cursor = db.cursor(dictionary=True)
            try:
                #no ORDER BY / LIMIT: we need every song so we can pick the best matches
                cursor.execute(
                    "SELECT s.song_id, s.title, s.artist, s.youtube_url, "
                    "       f.frequency_features "
                    "FROM songs s "
                    "JOIN song_audio_features f ON f.song_id = s.song_id"
                )
                rows = cursor.fetchall()
            finally:
                cursor.close()
        finally:
            db.close()

        songs, vectors = [], []
        for row in rows:
            vec = getMagData(row)
            songs.append({k: v for k, v in row.items() if k != 'frequency_features'})
            vectors.append(vec / np.linalg.norm(vec))   #normalize to length 1 for cosine
        if not vectors:
            return songs, np.zeros((0, len(FFT._BAND_STARTS)), dtype=np.float32)
        return songs, np.vstack(vectors)

    def get_recommendations(file, limit=20):
        suffix = os.path.splitext(secure_filename(file.filename))[1] or '.mp3'
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            file.save(tmp)
            tmp_path = tmp.name
        try:
            freq_input, mag_input, track_length1 = FFT.analyizeFFT(tmp_path)
        finally:
            os.remove(tmp_path)

        input_vec = FFT.band_features(mag_input)
        input_vec = input_vec / np.linalg.norm(input_vec)

        # Matrix-Vector product to give all scores at once
        scores = library_matrix @ input_vec

        #highest scores first, keep the top `limit`
        best = np.argsort(scores)[::-1][:limit]
        songs = []
        for i in best:
            song = dict(library_songs[i])
            #will return a float cut off after 2 decimal places.
            song['score'] = math.trunc(float(scores[i]) * 100 * 100)/100
            songs.append(song)
        return songs
    
    #create a new function to get the actual float array extracted from the stuff in the db
    def getMagData(raw: dict):
        blob = raw["frequency_features"]
        vec = np.frombuffer(bytes(blob), dtype=np.float32)
        if vec.shape != FFT._BAND_STARTS.shape:
            raise ValueError(
                f"song {raw.get('song_id')} has {vec.size} values, expected "
                f"{FFT._BAND_STARTS.size}; repopulate song_audio_features"
            )
        return vec


    library_songs, library_matrix = load_library()


    def get_user_playlists(db):
        cursor = db.cursor(dictionary=True)
        try:
            cursor.execute(
                "SELECT playlist_id, playlist_name FROM playlists "
                "WHERE user_id = %s ORDER BY playlist_name",
                (session['user_id'],)
            )
            return cursor.fetchall()
        finally:
            cursor.close()

    @app.route('/home', methods=['GET', 'POST'])
    def home():
        if request.method == 'POST':
            file = request.files.get('uploaded_file')
            if not file or file.filename == '':
                return 'No file uploaded', 400
            filename = secure_filename(file.filename)
            print(f"Successfully uploaded {filename}")

            print(file)

            try:
                songs, error = get_recommendations(file), None
            except mysql.connector.Error as e:
                print(f"Could not load recommendations: {e}")
                songs, error = [], 'Could not load songs from the library.'

            user_playlists, playlist_error = [], None
            if session.get('user_id') is not None and songs:
                try:
                    db = get_db_connection()
                    try:
                        user_playlists = get_user_playlists(db)
                    finally:
                        db.close()
                except mysql.connector.Error as e:
                    print(f"Could not load playlists: {e}")
                    playlist_error = 'Could not load playlists. Please try again.'

            return jsonify(
                recommendations=render_template(
                    '_recommendations.html', songs=songs, error=error,
                    playlists=user_playlists, playlist_error=playlist_error
                ),
            )

        return render_template('index.html')

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            username = request.form.get('username', '').strip()
            password = request.form.get('password', '')

            db = get_db_connection()
            cursor = db.cursor(dictionary=True)

            try:
                cursor.execute(
                    "SELECT user_id, username, password_hash "
                    "FROM users WHERE username = %s OR email = %s",
                    (username, username)
                )

                users = cursor.fetchall()
            finally:
                cursor.close()
                db.close()

            user = next((user for user in users if check_password_hash(
                user['password_hash'], password
            )), None)
            if user:
                session.clear()
                session['user_id'] = user['user_id']
                session['username'] = user['username']

                return redirect(url_for('home'))

            return render_template(
                'login.html',
                error='Invalid username or password'
            )

        return render_template('login.html')

    @app.route('/sign-up', methods=['GET', 'POST'])
    def signUp():
        if request.method == 'POST':
            username = request.form.get('username', '').strip()
            email = request.form.get('email', '').strip()
            password = request.form.get('password', '')

            if not username or not email or not password:
                return render_template(
                    'sign-up.html',
                    error='Username, email address, and password are required.'
                )

            db = None
            cursor = None
            try:
                db = get_db_connection()
                cursor = db.cursor(dictionary=True)
                cursor.execute(
                    "SELECT user_id FROM users WHERE username = %s OR email = %s",
                    (username, email)
                )
                if cursor.fetchall():
                    return render_template(
                        'sign-up.html',
                        error='That username or email address is already registered.'
                    )

                cursor.execute(
                    "INSERT INTO users (username, email, password_hash) "
                    "VALUES (%s, %s, %s)",
                    (username, email, generate_password_hash(password))
                )
                db.commit()
            except mysql.connector.Error as error:
                if db is not None:
                    db.rollback()
                message = 'Registration failed. Please try again.'
                if error.errno == mysql.connector.errorcode.ER_DUP_ENTRY:
                    message = 'That username or email address is already registered.'
                return render_template('sign-up.html', error=message)
            finally:
                if cursor is not None:
                    cursor.close()
                if db is not None:
                    db.close()

            return redirect(url_for('login'))

        return render_template('sign-up.html')

    @app.route('/logout', methods=['POST'])
    def logout():
        session.clear()
        return redirect(url_for('home'))

    @app.route('/playlists', methods=['POST'])
    def create_playlist():
        if session.get('user_id') is None:
            return jsonify(error='Please sign in to create a playlist.'), 401

        # JSON requests cannot be submitted by a cross-site HTML form.
        if not request.is_json:
            return jsonify(error='Send the playlist name as JSON.'), 415
        data = request.get_json(silent=True)
        name = data.get('playlist_name') if isinstance(data, dict) else None
        if not isinstance(name, str) or not name.strip():
            return jsonify(error='Enter a playlist name.'), 400
        name = name.strip()
        if len(name) > 255:
            return jsonify(error='Playlist names must be 255 characters or fewer.'), 400

        db = None
        try:
            db = get_db_connection()
            cursor = db.cursor()
            try:
                cursor.execute(
                    "INSERT INTO playlists (user_id, playlist_name) VALUES (%s, %s)",
                    (session['user_id'], name)
                )
            finally:
                cursor.close()
            user_playlists = get_user_playlists(db)
            db.commit()
        except mysql.connector.Error as error:
            if db is not None:
                db.rollback()
            print(f"Could not create playlist: {error}")
            return jsonify(error='Could not create playlist. Please try again.'), 500
        finally:
            if db is not None:
                db.close()

        return jsonify(playlists=user_playlists, message='Playlist created.'), 201

    @app.route('/playlists/songs', methods=['POST'])
    def add_song_to_playlist():
        if session.get('user_id') is None:
            return jsonify(error='Please sign in to add songs to a playlist.'), 401
        if not request.is_json:
            return jsonify(error='Send the playlist and song IDs as JSON.'), 415
        data = request.get_json(silent=True)
        playlist_id = data.get('playlist_id') if isinstance(data, dict) else None
        song_id = data.get('song_id') if isinstance(data, dict) else None
        if any(type(value) is not int or not 1 <= value <= 2147483647
               for value in (playlist_id, song_id)):
            return jsonify(error='Choose a valid playlist and song.'), 400

        db = cursor = None
        try:
            db = get_db_connection()
            db.start_transaction()
            cursor = db.cursor(dictionary=True)
            # Serialize additions to this playlist before reading its positions.
            cursor.execute(
                "SELECT playlist_id FROM playlists "
                "WHERE playlist_id = %s AND user_id = %s FOR UPDATE",
                (playlist_id, session['user_id'])
            )
            if cursor.fetchone() is None:
                db.rollback()
                return jsonify(error='Playlist not found.'), 404
            cursor.execute("SELECT song_id FROM songs WHERE song_id = %s", (song_id,))
            if cursor.fetchone() is None:
                db.rollback()
                return jsonify(error='Song not found in the library.'), 404
            cursor.execute(
                "SELECT song_id FROM playlist_songs WHERE playlist_id = %s AND song_id = %s",
                (playlist_id, song_id)
            )
            if cursor.fetchone() is not None:
                db.rollback()
                return jsonify(error='This song is already in that playlist.'), 409
            cursor.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 AS next_position "
                "FROM playlist_songs WHERE playlist_id = %s",
                (playlist_id,)
            )
            position = cursor.fetchone()['next_position']
            cursor.execute(
                "INSERT INTO playlist_songs (playlist_id, song_id, position) VALUES (%s, %s, %s)",
                (playlist_id, song_id, position)
            )
            db.commit()
        except mysql.connector.Error as error:
            if db is not None:
                db.rollback()
            if error.errno == mysql.connector.errorcode.ER_DUP_ENTRY:
                return jsonify(error='This song is already in that playlist.'), 409
            print(f"Could not add song to playlist: {error}")
            return jsonify(error='Could not add song to playlist. Please try again.'), 500
        finally:
            if cursor is not None:
                cursor.close()
            if db is not None:
                db.close()

        return jsonify(message='Song added to playlist.'), 201

    @app.route('/playlists/<int:playlist_id>/songs/<int:song_id>/remove', methods=['POST'])
    def remove_song_from_playlist(playlist_id, song_id):
        wants_json = request.accept_mimetypes.best == 'application/json'
        if session.get('user_id') is None:
            if wants_json:
                return jsonify(error='Please sign in to remove songs from a playlist.'), 401
            return redirect(url_for('login'))

        token = session.get('playlist_remove_token')
        if not token or not compare_digest(
            request.form.get('csrf_token', '').encode(), token.encode()
        ):
            abort(400)

        db = cursor = None
        try:
            db = get_db_connection()
            cursor = db.cursor()
            # Delete only this user's playlist-song relationship.
            cursor.execute(
                "DELETE ps FROM playlist_songs AS ps "
                "JOIN playlists AS p ON ps.playlist_id = p.playlist_id "
                "WHERE ps.playlist_id = %s AND ps.song_id = %s AND p.user_id = %s",
                (playlist_id, song_id, session['user_id'])
            )
            if cursor.rowcount == 0:
                db.rollback()
                abort(404)
            db.commit()
        except mysql.connector.Error as error:
            if db is not None:
                db.rollback()
            print(f"Could not remove song from playlist: {error}")
            return jsonify(error='Could not remove song from playlist. Please try again.'), 500
        finally:
            if cursor is not None:
                cursor.close()
            if db is not None:
                db.close()

        if wants_json:
            return jsonify(message='Song removed from playlist.')
        return redirect(url_for('playlists'), code=303)

    @app.route('/playlists/<int:playlist_id>/<action>', methods=['POST'])
    def manage_playlist(playlist_id, action):
        wants_json = request.accept_mimetypes.best == 'application/json'
        if action not in ('rename', 'delete'):
            if wants_json:
                return jsonify(error='Invalid playlist action.'), 404
            abort(404)
        if session.get('user_id') is None:
            if wants_json:
                return jsonify(error='Please sign in to manage playlists.'), 401
            return redirect(url_for('login'))

        token = session.get('playlist_remove_token')
        if not token or not compare_digest(
            request.form.get('csrf_token', '').encode(), token.encode()
        ):
            if wants_json:
                return jsonify(error='Invalid CSRF token. Please refresh the page and try again.'), 400
            abort(400)

        if action == 'rename':
            name = request.form.get('playlist_name', '').strip()
            if not name or len(name) > 255:
                message = ('Enter a playlist name.' if not name else
                           'Playlist names must be 255 characters or fewer.')
                if wants_json:
                    return jsonify(error=message), 400
                flash(message, 'playlist-error')
                return redirect(url_for('playlists'), code=303)

        db = cursor = None
        try:
            db = get_db_connection()
            db.start_transaction()
            cursor = db.cursor(dictionary=True)
            # Check ownership even when renaming to the current name.
            cursor.execute(
                "SELECT playlist_id FROM playlists "
                "WHERE playlist_id = %s AND user_id = %s FOR UPDATE",
                (playlist_id, session['user_id'])
            )
            if cursor.fetchone() is None:
                db.rollback()
                if wants_json:
                    return jsonify(error='Playlist not found.'), 404
                abort(404)
            if action == 'rename':
                cursor.execute(
                    "UPDATE playlists SET playlist_name = %s "
                    "WHERE playlist_id = %s AND user_id = %s",
                    (name, playlist_id, session['user_id'])
                )
            else:
                cursor.execute(
                    "DELETE FROM playlists WHERE playlist_id = %s AND user_id = %s",
                    (playlist_id, session['user_id'])
                )
            db.commit()
        except mysql.connector.Error as error:
            if db is not None:
                db.rollback()
            print(f"Could not {action} playlist: {error}")
            message = f'Could not {action} playlist. Please try again.'
            if wants_json:
                return jsonify(error=message), 500
            flash(message, 'playlist-error')
            return redirect(url_for('playlists'), code=303)
        finally:
            if cursor is not None:
                cursor.close()
            if db is not None:
                db.close()

        if wants_json:
            if action == 'rename':
                return jsonify(success=True, playlist_name=name)
            return jsonify(success=True)
        return redirect(url_for('playlists'), code=303)

    @app.route('/playlists')
    def playlists():
        if session.get('user_id') is None:
            return redirect(url_for('login'))

        if 'playlist_id' in request.args:
            return redirect(url_for('playlists'))

        if 'playlist_remove_token' not in session:
            session['playlist_remove_token'] = token_urlsafe(32)

        db = get_db_connection()
        try:
            cursor = db.cursor(dictionary=True)
            try:
                cursor.execute(
                    "SELECT p.playlist_id, p.playlist_name, "
                    "COUNT(ps.song_id) AS song_count "
                    "FROM playlists AS p "
                    "LEFT JOIN playlist_songs AS ps "
                    "ON ps.playlist_id = p.playlist_id "
                    "WHERE p.user_id = %s "
                    "GROUP BY p.playlist_id, p.playlist_name "
                    "ORDER BY p.playlist_name, p.playlist_id",
                    (session['user_id'],)
                )
                user_playlists = cursor.fetchall()
                playlists_by_id = {}
                for playlist in user_playlists:
                    playlist['songs'] = []
                    playlists_by_id[playlist['playlist_id']] = playlist
                if user_playlists:
                    cursor.execute(
                        "SELECT ps.playlist_id, s.song_id, s.title, s.artist, s.youtube_url "
                        "FROM playlist_songs ps "
                        "JOIN songs s ON ps.song_id = s.song_id "
                        "JOIN playlists p ON ps.playlist_id = p.playlist_id "
                        "WHERE p.user_id = %s "
                        "ORDER BY ps.playlist_id, ps.position",
                        (session['user_id'],)
                    )
                    for song in cursor.fetchall():
                        playlists_by_id[song['playlist_id']]['songs'].append(song)
            finally:
                cursor.close()
        finally:
            db.close()

        return render_template('playlists.html', playlists=user_playlists)

    return app

if __name__ == '__main__':
    create_app().run(debug=True)
