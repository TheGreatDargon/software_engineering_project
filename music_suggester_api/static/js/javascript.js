// Shared page elements: query each fixed element once.
const audioInput = document.getElementById('audioInput');
const audioPlayer = document.getElementById('audioPlayer');
const audioSlider = document.getElementById('slider')
const playButton = document.getElementById('playButton');
const playIcon = document.getElementById('playIcon');
const audioPlayerVisual = playButton?.closest('.audioPlayerVisual');
const dropZone = document.getElementById('drop-zone');
const trackCard = document.getElementById('track-card');
const resultsSection = document.getElementById('results');
const selectionStatus = document.getElementById('selected-track');
const trackTitles = document.querySelectorAll('.track-title');
const trackArtist = document.getElementById('track-artist');
const trackFilename = document.getElementById('track-filename');
const playerStatus = document.getElementById('player-status');
const clearTrackButton = document.getElementById('clear-track');
const findSimilarButton = document.getElementById('find-similar');
const recommendationTable = document.querySelector('#results table.table');
const headers = Array.from(recommendationTable?.querySelectorAll('th.table-header') ?? []);
let selectionVersion = 0;
let selectedAudioURL = null;
let playbackRequestVersion = 0;

// Loaded with defer after the page markup is available.
// Metadata and artwork are optional; local controls never wait for a CDN.
let parseBlob;
let Kuroshiro;
let KuromojiAnalyzer;
let metadataToolsPromise;

function loadMetadataTools() {
    if (!metadataToolsPromise) {
        metadataToolsPromise = Promise.all([
            import('https://esm.sh/music-metadata@11'),
            import('https://esm.sh/kuroshiro@1.2.0'),
            import('https://esm.sh/kuroshiro-analyzer-kuromoji@1.1.0')
        ]).then(([metadata, kuroshiro, analyzer]) => {
            parseBlob = metadata.parseBlob;
            Kuroshiro = kuroshiro.default;
            KuromojiAnalyzer = analyzer.default;
        }).catch(error => {
            metadataToolsPromise = null;
            throw error;
        });
    }
    return metadataToolsPromise;
}

var player;
function onYouTubeIframeAPIReady() {
    player = new YT.Player('youtubeButton', {
        height: '0',
        width: '0',
        videoId: '6-gUFisDUvM?si=R0VMdl2i4ZBISjVe', // Replace with your video ID
    });
}

function playVideo() {
    if (player) player.playVideo();
}

function stopVideo() {
    if (player) player.pauseVideo();
}

// Sorting Table Javascript

function setAriaSortAttributes(headers, index) {
    const ascending = headers[index].getAttribute('aria-sort') !== 'ascending';
    headers.forEach((header, headerIndex) => {
        header.setAttribute('aria-sort', headerIndex === index
            ? (ascending ? 'ascending' : 'descending')
            : 'none');
    });
    return ascending;
}

function sortTableByColumn(table, columnIndex, ascending) {
    const body = table.tBodies[0];
    const header = table.tHead.rows[0].cells[columnIndex];
    const direction = ascending ? 1 : -1;
    const collator = new Intl.Collator('en', { sensitivity: 'base', numeric: true });
    const numeric = header.dataset.sortType === 'number';
    const value = row => {
        const text = row.cells[columnIndex].textContent.trim();
        return numeric
            ? Number.parseFloat(row.dataset[header.dataset.sortKey] ?? text)
            : text;
    };
    const rows = Array.from(body.rows).sort((a, b) => {
        const left = value(a);
        const right = value(b);
        if (numeric) {
            if (Number.isNaN(left)) return Number.isNaN(right) ? 0 : 1;
            if (Number.isNaN(right)) return -1;
            return (left - right) * direction;
        }
        return collator.compare(left, right) * direction;
    });
    body.replaceChildren(...rows);
    rows.forEach((row, index) => {
        const number = row.querySelector('[data-row-number]');
        if (number) number.textContent = index + 1;
    });
}

headers.forEach((header, index) => {
    const button = header.querySelector('[data-sort-column]');
    if (!button) return;
    header.addEventListener('click', () => {
        if (button.disabled) return;
        const ascending = setAriaSortAttributes(headers, index);
        sortTableByColumn(recommendationTable, index, ascending);
    });
});

// Playlist dropdowns use native popovers for toggling and outside click dismissal
function positionPlaylistDropdown(menu) {
    if (!menu.matches(':popover-open')) return;
    const button = menu.previousElementSibling.getBoundingClientRect();
    const gap = 8;
    const left = Math.max(gap, Math.min(button.right - menu.offsetWidth,
        window.innerWidth - menu.offsetWidth - gap));
    const top = button.bottom + gap + menu.offsetHeight <= window.innerHeight - gap
        ? button.bottom + gap
        : Math.max(gap, button.top - menu.offsetHeight - gap);
    menu.style.left = `${left}px`;
    menu.style.top = `${top}px`;
}

// Capture beforetoggle so this also works for rows inserted after an upload
recommendationTable?.addEventListener('beforetoggle', event => {
    const menu = event.target;
    if (!menu.matches('.playlist-dropdown') || event.newState !== 'open') return;
    requestAnimationFrame(() => positionPlaylistDropdown(menu));
}, true);

recommendationTable?.addEventListener('click', event => {
    const button = event.target.closest('[data-create-playlist]');
    if (!button) return;
    const menu = button.closest('.playlist-dropdown');
    const form = menu.querySelector('.playlist-create-form');
    menu.querySelector('.playlist-status').textContent = '';
    form.hidden = !form.hidden;
    button.setAttribute('aria-expanded', String(!form.hidden));
    positionPlaylistDropdown(menu);
    if (!form.hidden) form.elements.playlist_name.focus({ preventScroll: true });
});

recommendationTable?.addEventListener('click', async event => {
    const option = event.target.closest('.playlist-option');
    if (!option || option.disabled) return;
    const menu = option.closest('.playlist-dropdown');
    if (menu.dataset.addingSong) return;
    menu.dataset.addingSong = 'true';
    option.disabled = true;
    const status = menu.querySelector('.playlist-status');
    const rowStatus = menu.nextElementSibling;
    rowStatus.textContent = '';
    status.textContent = 'Adding song…';
    positionPlaylistDropdown(menu);
    try {
        const response = await fetch(menu.dataset.addSongUrl, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                playlist_id: Number(option.dataset.playlistId),
                song_id: Number(menu.dataset.songId)
            })
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'Could not add song to playlist. Please try again.');
        status.textContent = '';
        rowStatus.textContent = data.message;
        if (menu.matches(':popover-open')) menu.hidePopover();
    } catch (error) {
        status.textContent = error.message;
        if (!menu.matches(':popover-open')) rowStatus.textContent = error.message;
    } finally {
        delete menu.dataset.addingSong;
        option.disabled = false;
        positionPlaylistDropdown(menu);
    }
});

recommendationTable?.addEventListener('submit', async event => {
    const form = event.target;
    if (!form.matches('.playlist-create-form')) return;
    event.preventDefault();
    const menu = form.closest('.playlist-dropdown');
    const status = menu.querySelector('.playlist-status');
    const input = form.elements.playlist_name;
    const name = input.value.trim();
    if (!name || Array.from(name).length > 255) {
        status.textContent = !name ? 'Enter a playlist name.'
            : 'Playlist names must be 255 characters or fewer.';
        positionPlaylistDropdown(menu);
        input.focus({ preventScroll: true });
        return;
    }
    const submit = form.querySelector('[type="submit"]');
    if (submit.disabled) return;
    submit.disabled = input.disabled = true;
    status.textContent = 'Creating playlist…';
    positionPlaylistDropdown(menu);
    try {
        const response = await fetch(form.action, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ playlist_name: name })
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'Could not create playlist. Please try again.');
        recommendationTable.querySelectorAll('.playlist-options').forEach(list => {
            const options = data.playlists.map(playlist => {
                const option = document.createElement('button');
                option.type = 'button';
                option.className = 'playlist-option';
                option.dataset.playlistId = playlist.playlist_id;
                option.textContent = playlist.playlist_name;
                return option;
            });
            list.replaceChildren(...options);
            positionPlaylistDropdown(list.closest('.playlist-dropdown'));
        });
        status.textContent = data.message;
        form.reset();
        form.hidden = true;
        menu.querySelector('[data-create-playlist]').setAttribute('aria-expanded', 'false');
    } catch (error) {
        status.textContent = error.message;
    } finally {
        submit.disabled = input.disabled = false;
        positionPlaylistDropdown(menu);
    }
});

// Close on scrolling or resizing rather than leaving a menu away from its button
function closePlaylistDropdown(event) {
    if (event.target instanceof Element && event.target.closest('.playlist-dropdown')) return;
    recommendationTable.querySelector('.playlist-dropdown:popover-open')?.hidePopover();
}
if (recommendationTable) {
    document.addEventListener('scroll', closePlaylistDropdown, true);
    window.addEventListener('resize', closePlaylistDropdown);
}

// Audio Javascript

async function playAudio() {
    if (!selectedAudioURL) return;
    const requestVersion = ++playbackRequestVersion;
    playerStatus.textContent = '';
    if (audioPlayer.ended) audioPlayer.currentTime = 0;
    try {
        await audioPlayer.play();
    } catch (error) {
        // A deliberate pause, clear, or file replacement cancels the old request.
        if (requestVersion !== playbackRequestVersion || error.name === 'AbortError') return;
        audioPlayer.pause();
        syncPlayback();
        playerStatus.textContent = error.name === 'NotAllowedError'
            ? 'Playback was blocked. Press Play to try again.'
            : 'This file could not be played. Please choose another MP3.';
    }
}

function stopAudio() {
    playbackRequestVersion++;
    audioPlayer.pause();
}

function setButtonPlaying(button, playing) {
    const icon = button === playButton ? playIcon : button.querySelector('.playIcon');
    const visual = button === playButton ? audioPlayerVisual : button.closest('.audioPlayerVisual');
    icon.textContent = playing ? '⏸' : '▶';
    visual.style.animation = 'spin 7s infinite linear';
    visual.style.animationPlayState = playing ? 'running' : 'paused';
    button.setAttribute('aria-pressed', String(playing));
    button.setAttribute('aria-label', playing ? 'Pause preview' : 'Play preview');
}

function isButtonPlaying(button) {
    return button === playButton
        ? !audioPlayer.paused && !audioPlayer.ended && !audioPlayer.error
        : button.getAttribute('aria-pressed') === 'true';
}

playButton?.addEventListener('click', () => {
    isButtonPlaying(playButton) ? stopAudio() : playAudio();
});


async function getiTunesCoverArt(query) {
    const kuroshiro = new Kuroshiro();
    await kuroshiro.init(new KuromojiAnalyzer({
        dictPath: "https://cdn.jsdelivr.net/npm/kuromoji@0.1.2/dict/"
    }));

    const result = await kuroshiro.convert(query, {
        to: "romaji"
    });

    const url = `https://itunes.apple.com/search?term=${query}&entity=album&limit=1`;
    console.log(url)

    try {
        const response = await fetch(url);
        const data = await response.json();

        if (data.results && data.results.length > 0) {
            const albumData = data.results[0];
            // Default artworkUrl100 is 100x100px.
            // Replace '100x100bb' with higher resolution like '600x600bb'
            const lowResArt = albumData.artworkUrl100;
            const highResArt = lowResArt.replace('100x100bb', '600x600bb');

            return {
                albumName: albumData.collectionName,
                artistName: albumData.artistName,
                artworkUrl: highResArt
            };
        }
        return null;
    } catch (error) {
        console.error('Error fetching iTunes artwork:', error);
        return null;
    }
}

// One active selection handler coordinates immediate UI and optional metadata.
async function handleFileSelection(event) {
    const file = event.target.files[0];
    if (!file) return; // Cancelling the picker preserves the selection.
    if (!/\.mp3$/i.test(file.name)) {
        clearSelection('Please choose an MP3 file.');
        return;
    }
    const version = ++selectionVersion;
    resetPreview();
    selectedAudioURL = URL.createObjectURL(file);
    audioPlayer.src = selectedAudioURL;
    selectionStatus.classList.remove('track-error');
    selectionStatus.textContent = `Selected ${file.name}. Finding recommendations…`;
    trackFilename.textContent = file.name;
    dropZone.hidden = true;
    trackCard.hidden = resultsSection.hidden = false;
    document.body.classList.add('has-track');

    // Send the upload to Flask and show the returned recommendations.
    recommendationTable.tBodies[0].replaceChildren();
    fetch('/home', { method: 'POST', body: new FormData(audioInput.form) })
        .then(response => {
            if (!response.ok) throw new Error(`Upload failed: ${response.status}`);
            return response.json();
        })
        .then(data => {
            if (version !== selectionVersion) return;
            recommendationTable.tBodies[0].innerHTML = data.recommendations;
        })
        .catch(error => {
            console.error('Error uploading song:', error);
            if (version === selectionVersion) selectionStatus.textContent = 'Could not get recommendations. Please try again.';
        });

    try {
        await loadMetadataTools();
        if (version !== selectionVersion) return;
        const metadata = await parseBlob(file);
        trackTitles.forEach(el => el.textContent = metadata.common.title);
        trackArtist.textContent = metadata.common.artist;
        const query = [metadata.common.artist, metadata.common.album].filter(Boolean).join('+');
        if (!query || version !== selectionVersion) return;
        const coverArt = await getiTunesCoverArt(query);
        // A previous selection must never overwrite the current track's artwork.
        if (version !== selectionVersion) return;
        if (coverArt) {
            playButton.style.backgroundImage = `url('${coverArt.artworkUrl}')`;
            playButton.style.backgroundSize = 'cover';
        } else {
            playButton.style.backgroundImage = 'unset';
        }
    } catch (error) {
        console.error('Error parsing audio metadata:', error);
    }
}

audioInput?.addEventListener('change', handleFileSelection);

audioSlider?.addEventListener('change', () => {
    audioPlayer.volume = slider.value / 100;
})

function syncPlayback() {
    setButtonPlaying(playButton, isButtonPlaying(playButton));
}

function resetPreview() {
    stopAudio();
    audioPlayer.removeAttribute('src');
    audioPlayer.load();
    if (selectedAudioURL) URL.revokeObjectURL(selectedAudioURL);
    selectedAudioURL = null;
    playButton.style.removeProperty('background-image');
    playerStatus.textContent = '';
    syncPlayback();
}

function clearSelection(message = '') {
    selectionVersion++;
    resetPreview();
    audioInput.value = '';
    trackTitles.forEach(el => el.textContent = '');
    trackArtist.textContent = '';
    trackFilename.textContent = '';
    recommendationTable.tBodies[0].replaceChildren();
    selectionStatus.textContent = message;
    selectionStatus.classList.toggle('track-error', Boolean(message));
    trackCard.hidden = resultsSection.hidden = true;
    dropZone.hidden = false;
    dropZone.classList.remove('dragging');
    document.body.classList.remove('has-track');
}

function initializePageInterface() {
    for (const name of ['dragenter', 'dragover']) {
        dropZone.addEventListener(name, event => {
            event.preventDefault();
            dropZone.classList.add('dragging');
        });
    }
    dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragging'));
    dropZone.addEventListener('drop', event => {
        event.preventDefault();
        dropZone.classList.remove('dragging');
        if (!event.dataTransfer.files.length) return;
        const selection = new DataTransfer();
        selection.items.add(event.dataTransfer.files[0]);
        audioInput.files = selection.files;
        audioInput.dispatchEvent(new Event('change', { bubbles: true }));
    });
    clearTrackButton.addEventListener('click', () => {
        clearSelection();
        audioInput.focus();
    });
    findSimilarButton.addEventListener('click', () => {
        if (!audioInput.files.length) return;
        resultsSection.hidden = false;
        resultsSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
    for (const name of ['play', 'pause', 'ended', 'emptied']) audioPlayer.addEventListener(name, syncPlayback);
    audioPlayer.addEventListener('error', () => {
        audioPlayer.pause();
        syncPlayback();
        playerStatus.textContent = 'This file could not be played. Please choose another MP3.';
    });

    playButton.disabled = false;
    recommendationTable.querySelectorAll('[data-sort-column]').forEach(control => control.disabled = false);
}

if (audioInput && recommendationTable) initializePageInterface();

// My Playlists page controls.
if (document.querySelector('.playlists-section')) {
    function initializePlaylistControls(root) {
        root.querySelectorAll('[data-playlist-toggle]').forEach(button => {
            button.addEventListener('click', () => {
                const expand = button.getAttribute('aria-expanded') !== 'true';
                root.querySelectorAll('[data-playlist-toggle]').forEach(toggle => {
                    const open = toggle === button && expand;
                    toggle.setAttribute('aria-expanded', String(open));
                    document.getElementById(toggle.getAttribute('aria-controls')).hidden = !open;
                });
            });
        });
        root.querySelectorAll('[data-remove-song]').forEach(form => {
            form.addEventListener('submit', async event => {
                event.preventDefault();
                const card = form.closest('.playlist-card');
                const status = card.querySelector('[data-playlist-status]');
                const button = form.querySelector('button');
                status.textContent = '';
                button.disabled = true;
                try {
                    const response = await fetch(form.action, {
                        method: 'POST',
                        headers: { Accept: 'application/json' },
                        body: new FormData(form)
                    });
                    const data = await response.json().catch(() => ({}));
                    if (!response.ok || response.redirected) {
                        throw new Error(data.error || 'Could not remove song from playlist. Please try again.');
                    }
                    const row = form.closest('tr');
                    const body = row.parentElement;
                    row.remove();
                    const count = body.rows.length;
                    card.querySelector('[data-song-count]').textContent = `${count} ${count === 1 ? 'song' : 'songs'}`;
                    if (count === 0) {
                        body.closest('.table-scroll').remove();
                        card.querySelector('[data-playlist-empty]').hidden = false;
                    }
                } catch (error) {
                    status.textContent = error.message;
                    button.disabled = false;
                }
            });
        });
        root.querySelectorAll('[data-rename-playlist]').forEach(button => {
            const form = document.getElementById(button.getAttribute('aria-controls'));
            const actions = button.closest('.playlist-actions');
            const cancel = form.querySelector('[data-cancel-rename]');
            button.addEventListener('click', () => {
                form.hidden = false;
                actions.hidden = true;
                button.setAttribute('aria-expanded', 'true');
                form.elements.playlist_name.focus();
                form.elements.playlist_name.select();
            });
            cancel.addEventListener('click', () => {
                form.reset();
                form.hidden = true;
                actions.hidden = false;
                button.setAttribute('aria-expanded', 'false');
                button.focus();
            });
            form.addEventListener('submit', async event => {
                event.preventDefault();
                const submit = form.querySelector('[type="submit"]');
                if (submit.disabled) return;
                const card = form.closest('.playlist-card');
                const status = card.querySelector('[data-playlist-status]');
                const input = form.elements.playlist_name;
                const body = new FormData(form);
                status.textContent = '';
                submit.disabled = cancel.disabled = input.disabled = true;
                try {
                    const response = await fetch(form.action, {
                        method: 'POST',
                        headers: { Accept: 'application/json' },
                        body
                    });
                    const data = await response.json().catch(() => ({}));
                    if (!response.ok || response.redirected) {
                        throw new Error(data.error || 'Could not rename playlist. Please try again.');
                    }
                    card.querySelector('.playlist-name').textContent = data.playlist_name;
                    input.value = input.defaultValue = data.playlist_name;
                    form.hidden = true;
                    actions.hidden = false;
                    button.setAttribute('aria-expanded', 'false');
                    button.focus();
                } catch (error) {
                    status.textContent = error.message;
                } finally {
                    submit.disabled = cancel.disabled = input.disabled = false;
                }
            });
        });
        root.querySelectorAll('.playlist-delete-form').forEach(form => {
            form.addEventListener('submit', async event => {
                event.preventDefault();
                const submit = form.querySelector('[type="submit"]');
                if (submit.disabled || !window.confirm('Delete this playlist?')) return;
                const card = form.closest('.playlist-card');
                const status = card.querySelector('[data-playlist-status]');
                status.textContent = '';
                submit.disabled = true;
                try {
                    const response = await fetch(form.action, {
                        method: 'POST',
                        headers: { Accept: 'application/json' },
                        body: new FormData(form)
                    });
                    const data = await response.json().catch(() => ({}));
                    if (!response.ok || response.redirected) {
                        throw new Error(data.error || 'Could not delete playlist. Please try again.');
                    }
                    const list = card.closest('.playlist-list');
                    card.remove();
                    if (!list.children.length) {
                        list.remove();
                        root.querySelector('[data-no-playlists]').hidden = false;
                    }
                } catch (error) {
                    status.textContent = error.message;
                } finally {
                    submit.disabled = false;
                }
            });
        });
    }
    const content = document.querySelector('[data-playlists-content]');
    initializePlaylistControls(content);

    const createButton = document.getElementById('create-playlist-button');
    const createForm = document.getElementById('create-playlist-form');
    const cancelButton = document.getElementById('create-playlist-cancel');
    const createStatus = document.getElementById('create-playlist-status');
    const nameInput = createForm.elements.playlist_name;
    const submitButton = createForm.querySelector('[type="submit"]');

    function closeCreateForm() {
        createForm.reset();
        createForm.hidden = true;
        createButton.setAttribute('aria-expanded', 'false');
    }

    createButton.addEventListener('click', () => {
        createForm.hidden = false;
        createButton.setAttribute('aria-expanded', 'true');
        createStatus.textContent = '';
        nameInput.focus();
    });
    cancelButton.addEventListener('click', () => {
        closeCreateForm();
        createStatus.textContent = '';
        createButton.focus();
    });
    createForm.addEventListener('submit', async event => {
        event.preventDefault();
        if (submitButton.disabled) return;
        const name = nameInput.value.trim();
        if (!name || Array.from(name).length > 255) {
            createStatus.textContent = !name ? 'Enter a playlist name.'
                : 'Playlist names must be 255 characters or fewer.';
            nameInput.focus();
            return;
        }
        submitButton.disabled = nameInput.disabled = cancelButton.disabled = createButton.disabled = true;
        createStatus.textContent = 'Creating playlist...';
        let created = false;
        try {
            const response = await fetch(createForm.action, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ playlist_name: name })
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || 'Could not create playlist. Please try again.');
            created = true;
            const pageResponse = await fetch(createForm.dataset.playlistsUrl);
            if (!pageResponse.ok || pageResponse.redirected) throw new Error('Could not refresh playlists.');
            const page = new DOMParser().parseFromString(await pageResponse.text(), 'text/html');
            const updated = page.querySelector('[data-playlists-content]');
            if (!updated) throw new Error('Could not refresh playlists.');
            const expanded = content.querySelector('[data-playlist-toggle][aria-expanded="true"]')?.getAttribute('aria-controls');
            content.replaceChildren(...updated.childNodes);
            initializePlaylistControls(content);
            if (expanded) {
                const toggle = content.querySelector(`[aria-controls="${expanded}"]`);
                if (toggle) {
                    toggle.setAttribute('aria-expanded', 'true');
                    document.getElementById(expanded).hidden = false;
                }
            }
            closeCreateForm();
            createStatus.textContent = data.message;
        } catch (error) {
            createStatus.textContent = created
                ? 'Playlist created, but the list could not refresh. Please refresh the page.'
                : error.message;
        } finally {
            submitButton.disabled = nameInput.disabled = cancelButton.disabled = createButton.disabled = false;
            if (createForm.hidden) createButton.focus();
        }
    });
}
