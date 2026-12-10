#tutorial taken from here: https://www.geeksforgeeks.org/numpy/numpy-for-fast-fourier-transform-fft-analysis/
#tutorial taken from here: https://librosa.org/doc/main/auto_tutorials/01-intro/01-load.html
from flask import json
import numpy as np
import matplotlib.pyplot as plt
import librosa
from pathlib import Path
import db

NUM_BANDS = 256
MIN_FREQ = 20.0          # Hz, roughly the bottom of human hearing
SAMPLE_RATE = 22050
TARGET_LEN = 60 * SAMPLE_RATE
_pos_freqs = np.fft.rfftfreq(TARGET_LEN, 1 / SAMPLE_RATE)   # positive half of the spectrum
_edges_hz = np.geomspace(MIN_FREQ, SAMPLE_RATE / 2, NUM_BANDS + 1)
_BAND_STARTS = np.unique(np.searchsorted(_pos_freqs, _edges_hz[:-1]))
AUDIO_EXTS = {'.mp3', '.wav', '.flac', '.ogg', '.m4a'}


#call the function to run a file through FTT analysis
def analyizeFFT(filePath):
    file = filePath
    if (librosa.get_duration(path = file) < 75.0):
        signal, sample_rate = librosa.load(file, duration = librosa.get_duration(path = file))
    else: 
        signal, sample_rate = librosa.load(file, offset = 11.0, duration = 60.0)

    #if we can make sure that N will be the same for any input track it will improve thigns during the 
    #graphing/testing similarity score step
    target_len = 60 * 22050
    if len(signal) < target_len:
        signal = np.pad(signal, (0, target_len - len(signal)))
    else:
        signal = signal[:target_len]


    #FFT stuff
    fft_values = np.fft.fft(signal)
    N = len(signal)
    T = 1/sample_rate

    freq = np.fft.fftfreq(N,T)
    magnitude = np.abs(fft_values)

    #current Similarity score method only needs magnitude, graphing requires all 3 here
    return (freq, magnitude, N)


def band_features(magnitude):
    #fft output is mirrored for real audio, so only the positive half carries information
    half = magnitude[:len(_pos_freqs)]
    sums = np.add.reduceat(half, _BAND_STARTS)
    counts = np.diff(np.append(_BAND_STARTS, len(half)))
    return (sums / counts).astype(np.float32)

#I always make things harder than they need to be. Librosa has built in tempo check: https://librosa.org/doc-playground/0.7.2/generated/librosa.beat.tempo.html
def analyizeBPM(filePath):
    #grab the audio, throw it into an envelope
    signal, sample_rate = librosa.load(filePath, offset = 11.0, duration = 60.0)
    onset_env = librosa.onset.onset_strength(y=signal, sr=sample_rate)

    #get the tempo (bpm) which will be an np.array, cast it to int
    tempo = librosa.feature.tempo(onset_envelope=onset_env, sr=sample_rate)
    tempo = tempo.astype(int) #i want it as an int
    print(f"Beats Per Minute: {tempo}")

def cosine_sim(a, b):
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))

#convert to byte stream to store in db
def mp3Convert(filePath):
    file = filePath
    #only care about storing as much info as we take for the frequency stuff
    if (librosa.get_duration(path = file) < 75.0):
        signal, sample_rate = librosa.load(file, duration = librosa.get_duration(path = file))
    else: 
        signal, sample_rate = librosa.load(file, offset = 11.0, duration = 60.0)

    # Scale float32 (-1.0 to 1.0) to int16 (-32768 to 32767) and convert to bytes 
    y_int16 = (np.clip(signal, -1.0, 1.0) * 32767).astype(np.int16)
    raw_bytes = y_int16.tobytes()
    return raw_bytes


#first we get the info of .music_files into the database IF ITS EMPTY
location = Path("../.music_files")

def song_name_parts(file):
    stem = file.stem
    if " - " in stem:
        artist, title = stem.split(" - ", 1)
    else:
        artist, title = "Unknown", stem
    return artist.strip()[:255], title.strip()[:255]

conn = db.get_db_connection()
cursor = conn.cursor() #used as a pointer to go through the databse
songid = 0

#check if empty, then run
cursor.execute("SELECT * from song_audio_features")
tables = cursor.fetchall()
if not tables:

    ###CHANGE FILEPATH TO WHERE EVER YOUR ABSOLUTE PATH IS FOR MUSIC
    for file in location.iterdir():
        if not file.is_file() or file.suffix.lower() not in AUDIO_EXTS:
            print(f"Skipping {file}")
            continue
        print(str(file))
        #I think only magnitude is needed but maybe we should store all 3?
        freq_DB, mag_DB, track_length2 = analyizeFFT(file)

        #Store as blob to drop size of data
        freq_blob = band_features(mag_DB).tobytes()
        songid += 1

        #waveform_feature can't be null so im assuming that we are trying to store the mp3 as a json
        raw_bytes = mp3Convert(file)
        jsonpayload = {
            "filename": str(file),
            "audio_base64": str(raw_bytes)
        }
        wave_data = json.dumps(jsonpayload)
        
        cursor.execute("INSERT INTO song_audio_features(song_id, waveform_features, frequency_features) VALUES (%s, %s, %s)", (songid, wave_data, freq_blob))
        conn.commit()
    print("Database populated sucessfully")

#close connection
cursor.close()
conn.close()
    
#initiate input file given by user
#file = ".music_files/Doechii - Anxiety (Official Video).mp3"
#freq_input, mag_input, track_length1 = analyizeFFT(file)
#print(f"your input song is {file}")
#analyizeBPM(file) #Check Anxiety, a song that samples Somebody that I used to know, 
                    #against somebody that I used to know

#start database track checks
#file = ".music_files/Gotye - Somebody That I Used To Know (feat. Kimbra) [Official Music Video] 4.mp3"
#freq_DB, mag_DB, track_length2 = analyizeFFT(file)
#analyizeBPM(file)

#cosine check on the two magnitudes, IDK if its that good
#score = cosine_sim(mag_input, mag_DB) * 100
#score = int(score)
#print(f"Similarity Score = {score}")

#file = ".music_files/Labi Siffre - I Got The... (1975) 4.mp3"
#freq_DB, mag_DB, track_length2 = analyizeFFT(file)
#analyizeBPM(file)

#score = cosine_sim(mag_input, mag_DB) * 100
#score = int(score)
#print(f"Similarity Score = {score}")

#file = ".music_files/The White Stripes - Seven Nation Army (Official Music Video) 4.mp3"
#freq_DB, mag_DB, track_length2 = analyizeFFT(file)
#analyizeBPM(file)

#score = cosine_sim(mag_input, mag_DB) * 100
#score = int(score)
#print(f"Similarity Score = {score}")

##graph the results // extreamly computationally expensive and is just for testing/learning.
#plt.subplots()
#plt.stem(freq_input[:track_length1//2], mag_input[:track_length1//2],linefmt='C0-', markerfmt='C0o', basefmt=' ', label='sig1')
#plt.stem(freq_DB[:track_length1//2], mag_DB[:track_length1//2], linefmt='C1-', markerfmt='C1o', basefmt=' ', label='sig2')
#plt.title(f"{file}(Magnitude Spectrum)")
#plt.xlabel('Frequency [Hz]')
#plt.ylabel('Magnitude')
#plt.tight_layout()

#curnt = plt.gca()
#curnt.set_xlim([0,5000])


#plt.show()

