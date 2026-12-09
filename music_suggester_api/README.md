# software_engineering_project

A Flask-based web application for suggesting songs based on similarity. Using a mysql database custom javascript, css, and python. It allows users to upload their song to the application and get songs from our database that are similar. Users can also sign-in and create a playlist of songs from the suggested songs they have been given.

---

## Features

### Index

The index page is the home page for the application. It features Sign up, Sign in, and file upload, Recommendations table after uploading a song, and Playlists page after logging in.

### Login

The login page features a login menu which allows users to access the playlists feature.

### Sign-up

The sign-up page allows users to sign up to the website so that they can create and add songs to playlists.

### Playlists

The Playlists page houses the playlists that users create which house the songs that users add to those playlists.

### Database

The database is written for mysql, the database is not included in the repository. To create your own database you can run the sql script on your own mysql server.

## Project Structure

```
music_suggester_api/
├── static/
|   ├──js/
|   |   ├── javascript.js
│   ├── styles.css
│   └── favicon.ico
├── templates/
|   ├── _recommendations.html
│   ├── auth-layout.html
|   ├── index.html
│   ├── login.html
│   ├── navigation.html
│   ├── playlists.html
|   └── sign-up.html
|   
├── app.py
├── db.py
├── FFT.py
├── song.py
├── students.db
└── README.md
```

---

## Requirements

```
Python 3.9+
Pip 26.x
Flask 3.1.3
```

## How to Setup

### Windows

<details>

1. Setup the Virtual Environment

```
python3 -m .venv venv
```

2. Change to your venv directory

```
cd .venv
```

3. install flask using pip

Required Packages:

```
pip install flask mysql-connector-python dotenv
```

Optionally:

```
pip install -r requirements.txt
```

4. Move into the music suggester api directory (if not already in the music suggester directory)

```
cd music_suggester_api
```

5. Run the App

```
python app.py
```

Access the application at [http://127.0.0.1:5000](http://127.0.0.1:5000)

</details>

### Mac/Linux

<details>

1. Setup Virtual Environment

```
python3 -m .venv venv
```

2. Activate Virtual Environment

```
source .venv/bin/activate.sh
```

**or**

You might need to use a different activation file depending on OS

```
source .venv/bin/activate.[script file extension here]
```

3. Install flask using pip

Required Packages:

```
pip install flask mysql-connector-python dotenv
```

Optionally:

```
pip install -r requirements.txt
```

4. Move into the music suggester api directory (if not already in the music suggester directory)

```
cd music_suggester_api
```

5. Run the App

```
python app.py
```

Access the application at [http://127.0.0.1:5000](http://127.0.0.1:5000)

</details>

## Using requirements

You can also install python packages using pip requirements

`pip install -r requirements.txt`

## Usage Instructions

### Index

Upload mp3 file to "choose files" section by either dragging and dropping the song in or clicking "Choose Files" and browsing your file system for a song. The program will generate a list of suggested songs from the top 10 in our database which your are allowed to sort by title, artist, and similarity.

### Sign up

Enter username, email and password to sign up. After signing up the program will take you back to the home page. You can upload a song, and now create a playlist and or add a song to a playlist.

### Sign in

Enter username or email, and password. After signing in the program will take you back to the home page. You can upload a song, create playlists and or add to an existing playlist.

### Playlists

Signed in users can see their created playlists, create a new playlist, view playlists, and delete songs from the playlists.

---

## Routes Overview

| Route                  | Description                       |
| ---------------------- | --------------------------------- |
| `/`                    | Directs to home page              |
| `/home`                | Home page for uploading songs     |
| `/sign-up`             | User sign up page                 |
| `/login`               | Staff registration page           |
| `/logout`              | Logout current user               |
| `/playlists`           | Stores playlists created by users |

---

## Technologies Used

* **Backend:** Flask, JS, mysql.connector, werkzeug.security, werkzeug.utils, db, song, FFT
* **Frontend:** HTML, CSS, JS
* **Database:** Mysql

