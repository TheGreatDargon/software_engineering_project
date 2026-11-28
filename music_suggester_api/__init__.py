import os
import io
import mysql.connector
from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from werkzeug.security import check_password_hash
from werkzeug.utils import secure_filename
from .db import get_db_connection
from . import song as s

def create_app(test_config=None):
    # create and configure the app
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

    def get_recommendations(limit=50):
        # Songs from the library for the Recommended Songs table.
        # TODO: no similarity scores yet; each song gets score=None ("—").
        # Once the FFT comparison is stored/computed, set score and sort by it.
        db = get_db_connection()
        try:
            cursor = db.cursor(dictionary=True)
            try:
                cursor.execute(
                    "SELECT song_id, title, artist, youtube_url "
                    "FROM songs "
                    "ORDER BY title, artist "
                    "LIMIT %s",
                    (limit,)
                )
                songs = cursor.fetchall()
            finally:
                cursor.close()
        finally:
            db.close()

        for song in songs:
            song['score'] = None
        return songs

    @app.route('/home', methods=['GET', 'POST'])
    def home():
        if request.method == 'POST':
            # Called by fetch() in javascript.js: return only the table HTML.
            file = request.files.get('uploaded_file')
            if not file or file.filename == '':
                return 'No file uploaded', 400
            filename = secure_filename(file.filename)
            print(f"Successfully uploaded {filename}")

            try:
                songs, error = get_recommendations(), None
            except mysql.connector.Error as e:
                print(f"Could not load recommendations: {e}")
                songs, error = [], 'Could not load songs from the library.'

            return jsonify(
                recommendations=render_template(
                    '_recommendations.html', songs=songs, error=error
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
                    "FROM users WHERE username = %s",
                    (username,)
                )

                user = cursor.fetchone()
            finally:
                cursor.close()
                db.close()

            if user and check_password_hash(
                user['password_hash'], password
            ):
                session.clear()
                session['user_id'] = user['user_id']
                session['username'] = user['username']

                return redirect(url_for('home'))

            return render_template(
                'login.html',
                error='Invalid username or password'
            )

        return render_template('login.html')

    @app.route('/sign-up')
    def signUp():
        return render_template('sign-up.html')

    @app.route('/logout', methods=['POST'])
    def logout():
        session.clear()
        return redirect(url_for('home'))

    @app.route('/playlists')
    def playlists():
        if session.get('user_id') is None:
            return redirect(url_for('login'))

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
            finally:
                cursor.close()
        finally:
            db.close()

        return render_template('playlists.html', playlists=user_playlists)

    return app