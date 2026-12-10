import os
import io
import mysql.connector
import FFT
import numpy as np
import json
import re
import ast
import math
from flask import Flask, render_template, request, redirect, url_for, session, jsonify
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

    def get_recommendations(file, limit=10):
        # Songs from the library for the Recommended Songs table.
        # TODO: no similarity scores yet; each song gets score=None ("—").
        # Once the FFT comparison is stored/computed, set score and sort by it.
        db = get_db_connection()
        try:

            cursor = db.cursor(dictionary=True)
            try:
                freq_input, mag_input, track_length1 = FFT.analyizeFFT(file)
                cursor.execute(
                    "SELECT frequency_features "
                    "FROM song_audio_features "
                    "LIMIT %s",
                    (limit,)
                )
                songs = cursor.fetchall()
            finally:
                cursor.close()
        finally:
            db.close()

        for song in songs:
            #song is a database column named frequency_features that points to a dictionary 
            #with key "magnitude" pointing to a singular float array
            mag_db = getMagData(song)

            #will return a float cut off after 2 decimal places.
            song['score'] = math.trunc(FFT.cosine_sim(mag_input, mag_db) * 100 * 100)/100
        #process takes 13 seconds for 4 songs so it might take over a minute for the 
        #25 songs currently in the database.
        return songs
    
    #create a new function to get the actual float array extracted from the stuff in the db
    def getMagData(raw: dict): #really banking on song being a string
        if not isinstance(raw, dict):
            raise ValueError(f"Expected a JSON object/dict, got {type(parsed).__name__}")
        dir = "frequency_features"
        #values becomes a string "magnitude: {listoffloats}"
        jsonDict = raw[dir]

        if isinstance(jsonDict, str):
            inner_data = json.loads(jsonDict)
        elif isinstance(jsonDict, dict):
            inner_data = jsonDict
        else:
            raise ValueError(f"Unexpected frequency_features type: {type(jsonDict).__name__}")

        values = inner_data['magnitude']
        return [float(x) for x in values]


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
                songs, error = get_recommendations(file), None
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

if __name__ == '__main__':
    create_app().run(debug=True)