import streamlit as st
import yt_dlp
import deno
import os
import shutil
import re
import subprocess
from pathlib import Path

st.set_page_config(page_title="YT Vault", page_icon="▶", layout="centered")

# Ensure download directory exists
DOWNLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)
YTDLP_CONFIG_VERSION = "deno-ejs-bgutil-pot-2.0.1-hls-ffmpeg"

def format_size(size):
    if not size: return "0 B"
    for unit in ["B", "KB", "MB", "GB"]:
        if size < 1024:
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"

def estimate_format_size(media_format, duration, media_type):
    if not media_format:
        return None, True

    size = media_format.get("filesize")
    if size is not None:
        return size, False

    size = media_format.get("filesize_approx")
    if size is not None:
        return size, True

    if not duration:
        return None, True

    if media_type == "audio":
        bitrate = media_format.get("abr") or media_format.get("tbr")
    elif media_format.get("acodec") not in (None, "none"):
        bitrate = media_format.get("tbr")
        if not bitrate:
            bitrate = (media_format.get("vbr") or 0) + (media_format.get("abr") or 0)
    else:
        bitrate = media_format.get("vbr") or media_format.get("tbr")

    if not bitrate:
        return None, True
    return bitrate * 1000 * duration / 8, True

def format_size_label(size, is_estimated):
    if size is None:
        return "~unknown"
    return f"~{format_size(size)}" if is_estimated else format_size(size)

def format_duration(seconds):
    if not seconds: return "0:00"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    if h: return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"

def clean_error_message(error):
    return re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", str(error)).strip()

def show_fetch_error(error):
    error_message = clean_error_message(error)
    if "Failed to extract any player response" in error_message:
        st.error("The app is running, but YouTube did not return video details for this request.")
        st.info(
            "Try another public video. If several videos fail here but work locally, "
            "the hosting server may not be able to access YouTube."
        )
        st.caption(error_message)
    else:
        st.error(f"Failed to fetch content: {error_message}")

@st.cache_resource(show_spinner=False)
def setup_bgutil_pot_provider():
    """Install the matching bgutil token-generation script for yt-dlp."""
    deno_bin = deno.find_deno_bin()
    if not deno_bin:
        raise RuntimeError("Deno was not found. The PO Token Provider needs Deno 2 or newer.")

    provider_dir = Path.home() / "bgutil-ytdlp-pot-provider"
    server_dir = provider_dir / "server"
    git_bin = shutil.which("git")
    if not git_bin:
        raise RuntimeError("Git was not found. The PO Token Provider setup needs Git.")

    if not (server_dir / "package.json").is_file():
        if provider_dir.exists():
            shutil.rmtree(provider_dir)
        clone_command = [
            git_bin,
            "clone",
            "--single-branch",
            "--branch",
            "2.0.1",
            "https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git",
            str(provider_dir),
        ]
        clone_result = subprocess.run(
            clone_command,
            capture_output=True,
            text=True,
            timeout=180,
        )
        if clone_result.returncode != 0:
            details = (clone_result.stderr or clone_result.stdout or "No details returned").strip()
            raise RuntimeError(f"Could not download the PO Token Provider source: {details[-2000:]}")

    # This prepares the Deno-based generation script used by the yt-dlp plugin.
    install_result = subprocess.run(
        [deno_bin, "install", "--allow-scripts=npm:canvas", "--frozen"],
        cwd=str(server_dir),
        capture_output=True,
        text=True,
        timeout=300,
    )
    if install_result.returncode != 0:
        details = (install_result.stderr or install_result.stdout or "No details returned").strip()
        raise RuntimeError(f"Could not prepare the Deno PO Token Provider: {details[-2000:]}")

    return str(provider_dir)


def get_yt_dlp_options(**options):
    options["js_runtimes"] = {
        "deno": {"path": deno.find_deno_bin()}
    }
    return options

@st.cache_resource
def get_ffmpeg_path():
    found = shutil.which("ffmpeg")
    if found:
        return found
    candidates = [
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files (x86)\ffmpeg\bin\ffmpeg.exe",
    ]
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        pkg = os.path.join(local, "Microsoft", "WinGet", "Packages")
        if os.path.isdir(pkg):
            for d in os.listdir(pkg):
                if "ffmpeg" in d.lower():
                    for root, _, files in os.walk(os.path.join(pkg, d)):
                        if "ffmpeg.exe" in files:
                            candidates.append(os.path.join(root, "ffmpeg.exe"))
    for c in candidates:
        if os.path.exists(c):
            bin_dir = os.path.dirname(c)
            if bin_dir not in os.environ.get("PATH", ""):
                os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")
            return c
    return None

# --- UI STYLES ---
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500&family=Syne:wght@400;600;700;800&display=swap');

    html, body, [class*="css"], .stApp, .stApp p, .stApp label, .stApp span, .stApp h1, .stApp h2, .stApp h3 {
        font-family: 'Syne', sans-serif !important;
        color: #1e1e24 !important;
    }
    
    .stApp {
        background-color: #f7f7f9 !important;
    }
    
    .stTextInput input, div[data-baseweb="select"] > div {
        background-color: #ffffff !important;
        color: #1e1e24 !important;
        border-color: #dcdce0 !important;
    }
    
    .stTextInput input {
        font-family: 'JetBrains Mono', monospace !important;
        border-radius: 8px !important;
    }
    
    button[kind="primary"] {
        background-color: #ff4d4d !important;
        border-color: #ff4d4d !important;
        color: white !important;
    }
    button[kind="primary"]:hover {
        background-color: #e63946 !important;
    }
    
    /* Make dropdown popups light too */
    ul[role="listbox"], ul[role="listbox"] li {
        background-color: #ffffff !important;
        color: #1e1e24 !important;
    }

    .main-title {
        background: linear-gradient(135deg, #ff4d4d 30%, #1e1e24);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        font-weight: 800;
        font-size: 3rem;
    }
    
    div[data-testid="stStatusWidget"] {
        visibility: hidden;
    }
</style>
""", unsafe_allow_html=True)

st.markdown('<h1 class="main-title">▶ YT Vault</h1>', unsafe_allow_html=True)
st.caption("Download any YouTube video or audio — every resolution, every format. Hosted effortlessly on Streamlit.")

ffmpeg = get_ffmpeg_path()
if not ffmpeg:
    st.warning("⚠️ **ffmpeg not found** — Only formats with built-in audio are shown. Streamlit Cloud should install it via `packages.txt`.")

st.markdown("🔗 YouTube URL")
url_col, fetch_col = st.columns([5, 1])
with url_col:
    url_input = st.text_input(
        "YouTube URL",
        placeholder="https://www.youtube.com/watch?v=...",
        label_visibility="collapsed",
    ).strip()
with fetch_col:
    fetch_clicked = st.button("Fetch", type="primary")

if fetch_clicked:
    if not url_input:
        st.error("Enter a YouTube URL before fetching formats.")
    else:
        with st.spinner("Preparing YouTube support and fetching formats..."):
            try:
                setup_bgutil_pot_provider()
                with yt_dlp.YoutubeDL(get_yt_dlp_options(quiet=True, no_warnings=True)) as ydl:
                    info = ydl.extract_info(url_input, download=False)
                st.session_state.info = info
                st.session_state.current_url = url_input
                st.session_state.yt_dlp_config_version = YTDLP_CONFIG_VERSION
            except Exception as e:
                st.session_state.pop("info", None)
                st.session_state.pop("current_url", None)
                show_fetch_error(e)

if url_input and st.session_state.get("current_url") == url_input:
    # Initialize session state for caching between button presses
    if (
        "current_url" not in st.session_state
        or st.session_state.current_url != url_input
        or st.session_state.get("yt_dlp_config_version") != YTDLP_CONFIG_VERSION
    ):
        with st.spinner("Preparing YouTube support and fetching formats..."):
            try:
                setup_bgutil_pot_provider()
                with yt_dlp.YoutubeDL(get_yt_dlp_options(quiet=True, no_warnings=True)) as ydl:
                    info = ydl.extract_info(url_input, download=False)
                st.session_state.info = info
                st.session_state.current_url = url_input
                st.session_state.yt_dlp_config_version = YTDLP_CONFIG_VERSION
            except Exception as e:
                show_fetch_error(e)
                st.stop()
                
    info = st.session_state.info
    
    col1, col2 = st.columns([1, 2.5])
    with col1:
        st.image(info.get('thumbnail', ''), width="stretch")
    with col2:
        st.subheader(info.get('title', 'Unknown'))
        st.write(f"🎬 **{info.get('uploader', 'Unknown')}**  |  ⏱ **{format_duration(info.get('duration', 0))}**")
        
    formats = info.get("formats", [])
    duration = info.get("duration") or 0
    audio_only_formats = [
        f for f in formats
        if (f.get("vcodec") or "none") == "none"
        and (f.get("acodec") or "none") != "none"
    ]
    mp4_audio_format = max(
        (
            f for f in audio_only_formats
            if (f.get("acodec") or "none").startswith("mp4a")
            and f.get("ext") == "m4a"
        ),
        key=lambda f: f.get("abr") or 0,
        default=None,
    )
    best_audio_format = max(
        audio_only_formats,
        key=lambda f: f.get("abr") or f.get("tbr") or 0,
        default=None,
    )
    video_by_res = {}
    audio_formats = []
    seen_audio = set()

    for f in formats:
        vcodec = f.get("vcodec") or "none"
        acodec = f.get("acodec") or "none"
        height = f.get("height")
        abr = f.get("abr")
        tbr = f.get("tbr") or f.get("vbr") or 0
        fmt_id = f.get("format_id", "")
        ext = f.get("ext", "")

        if vcodec != "none" and height:
            has_audio = (acodec != "none")
            needs_merge = not has_audio
            if needs_merge and not ffmpeg:
                continue
            mp4_compatible = (
                ext == "mp4"
                and vcodec.startswith("avc1")
                and (
                    (has_audio and acodec.startswith("mp4a"))
                    or (needs_merge and mp4_audio_format is not None)
                )
            )
            size_bytes, size_is_estimated = estimate_format_size(f, duration, "video")
            if needs_merge:
                merge_audio = mp4_audio_format if mp4_compatible else best_audio_format
                audio_size, _ = estimate_format_size(merge_audio, duration, "audio")
                if size_bytes is not None and audio_size is not None:
                    size_bytes += audio_size
                else:
                    size_bytes = None
                size_is_estimated = True
            candidate = {
                "format_id": fmt_id, "label": f"{height}p", "ext": ext,
                "resolution": height, "has_audio": has_audio, "needs_merge": needs_merge,
                "mp4_compatible": mp4_compatible,
                "merge_audio_format_id": (
                    mp4_audio_format["format_id"]
                    if mp4_compatible and needs_merge
                    else None
                ),
                "output_format": (
                    "MP4/MKV" if needs_merge and ffmpeg
                    else "MP4" if mp4_compatible
                    else "MKV" if ffmpeg
                    else ext.upper()
                ),
                "tbr": tbr,
                "filesize": format_size_label(size_bytes, size_is_estimated),
            }
            existing = video_by_res.get(height)
            if (
                existing is None
                or (mp4_compatible and not existing["mp4_compatible"])
                or (
                    mp4_compatible == existing["mp4_compatible"]
                    and has_audio
                    and not existing["has_audio"]
                )
                or (
                    mp4_compatible == existing["mp4_compatible"]
                    and has_audio == existing["has_audio"]
                    and tbr > existing["tbr"]
                )
            ):
                video_by_res[height] = candidate

        if vcodec == "none" and acodec != "none" and abr:
            label = f"{int(abr)}kbps"
            if label not in seen_audio:
                seen_audio.add(label)
                size_bytes, size_is_estimated = estimate_format_size(f, duration, "audio")
                audio_formats.append({
                    "format_id": fmt_id, "label": label, "ext": ext,
                    "abr": float(abr),
                    "filesize": format_size_label(size_bytes, size_is_estimated),
                    "acodec": acodec,
                })

    video_formats = sorted(video_by_res.values(), key=lambda x: x["resolution"], reverse=True)
    audio_formats.sort(key=lambda x: x["abr"], reverse=True)

    max_resolution = max(
        (
            f.get("height") or 0
            for f in formats
            if (f.get("vcodec") or "none") != "none"
            and ((f.get("acodec") or "none") != "none" or ffmpeg)
        ),
        default=0,
    )
    max_resolution_formats = [
        f for f in formats
        if f.get("height") == max_resolution
        and (f.get("vcodec") or "none") != "none"
        and ((f.get("acodec") or "none") != "none" or ffmpeg)
    ]
    max_quality_video = max(
        max_resolution_formats,
        key=lambda f: (
            f.get("vbr") or max((f.get("tbr") or 0) - (f.get("abr") or 0), 0),
            f.get("fps") or 0,
        ),
        default=None,
    )
    if max_quality_video:
        max_video_has_audio = (max_quality_video.get("acodec") or "none") != "none"
        max_size_bytes, max_size_is_estimated = estimate_format_size(
            max_quality_video, duration, "video"
        )
        if not max_video_has_audio:
            source_video_codec = max_quality_video.get("vcodec") or ""
            max_video_is_mp4_compatible = (
                max_quality_video.get("ext") == "mp4"
                and source_video_codec.startswith("avc1")
                and mp4_audio_format is not None
            )
            max_audio_format = (
                mp4_audio_format if max_video_is_mp4_compatible else best_audio_format
            )
            max_audio_size, _ = estimate_format_size(max_audio_format, duration, "audio")
            if max_size_bytes is not None and max_audio_size is not None:
                max_size_bytes += max_audio_size
            else:
                max_size_bytes = None
            max_size_is_estimated = True

        max_video_codec = (max_quality_video.get("vcodec") or "unknown").split(".")[0].upper()
        max_video_container = (max_quality_video.get("ext") or "unknown").upper()
        max_size_label = format_size_label(max_size_bytes, max_size_is_estimated)
        if max_video_has_audio:
            audio_note = ""
        elif max_size_bytes is not None:
            audio_note = " (audio included in estimate)"
        else:
            audio_note = " (audio size unavailable)"
        st.info(
            f"Maximum available: **{max_resolution}p** · {max_video_codec}/{max_video_container} "
            f"· {max_size_label}{audio_note}"
        )
    
    st.markdown("---")
    st.caption("A ~ marks an estimated size; the actual download size may vary.")

    tab_vid, tab_aud = st.tabs(["🎬 Video", "🎵 Audio"])
    
    selected_format = None
    media_type = "video"
    selected_needs_merge = False
    resolution = 0
    selected_ext = "mp4"
    
    with tab_vid:
        st.write("### Choose Resolution")
        vid_options = {f"{v['label']}  |  {v['output_format']}  |  {v['filesize']}{' (Requires Merge)' if v['needs_merge'] else ''}": v for v in video_formats}
        if vid_options:
            vid_choice = st.selectbox("Available Formats:", list(vid_options.keys()), key="vid_box")
            st.button("⬇ Ready Video Download", type="primary", key="btn_vid", on_click=lambda: st.session_state.update({
                'start_dl': True, 'sel_fmt': vid_options[vid_choice]["format_id"],
                'sel_needs_merge': vid_options[vid_choice]["needs_merge"],
                'sel_type': 'video', 'sel_res': vid_options[vid_choice]["resolution"],
                'sel_ext': vid_options[vid_choice]["ext"],
                'sel_mp4_compatible': vid_options[vid_choice]["mp4_compatible"],
                'sel_merge_audio_fmt': vid_options[vid_choice]["merge_audio_format_id"],
            }))
            
    with tab_aud:
        st.write("### Choose Quality")
        aud_options = {f"{a['label']}  |  {a['acodec'].upper()}  |  {a['filesize']}": a for a in audio_formats}
        if aud_options:
            aud_choice = st.selectbox("Available Audio Formats:", list(aud_options.keys()), key="aud_box")
            audio_output_format = "MP3" if ffmpeg else aud_options[aud_choice]["ext"].upper()
            st.button(f"⬇ Ready Audio Download ({audio_output_format})", type="primary", key="btn_aud", on_click=lambda: st.session_state.update({
                'start_dl': True, 'sel_fmt': aud_options[aud_choice]["format_id"],
                'sel_needs_merge': False, 'sel_type': 'audio', 'sel_res': 0, 'sel_ext': aud_options[aud_choice]["ext"]
            }))

    if st.session_state.get('start_dl', False):
        st.markdown("---")
        clean_title = re.sub(r'[\\/:*?"<>|]', '', info.get('title', 'Video'))
        sel_type = st.session_state.sel_type
        sel_res = st.session_state.sel_res
        sel_needs_merge = st.session_state.sel_needs_merge
        sel_fmt = st.session_state.sel_fmt
        sel_ext = st.session_state.sel_ext
        sel_mp4_compatible = st.session_state.get("sel_mp4_compatible", False)
        sel_merge_audio_fmt = st.session_state.get("sel_merge_audio_fmt")
        
        if sel_type == 'audio':
            filename_base = f"{clean_title} [Audio]"
        else:
            filename_base = f"{clean_title} [{sel_res}p]"
            
        progress_bar = st.progress(0)
        progress_text = st.empty()
        
        def yt_progress_hook(d):
            if d['status'] == 'downloading':
                total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                downloaded = d.get('downloaded_bytes') or 0
                if total > 0:
                    progress_bar.progress(min(downloaded / total, 1.0))
                speed = format_size(d.get('speed') or 0) + "/s"
                eta = f"{int(d.get('eta') or 0)}s"
                progress_text.text(f"Downloading... {format_size(downloaded)} / {format_size(total)} | Speed: {speed} | ETA: {eta}")
            elif d['status'] == 'finished':
                progress_bar.progress(1.0)
                progress_text.text("Download fetched! Processing media... (this may take a moment)")
                
        # Generate random unique ID to save files temporarily
        import uuid
        job_id = str(uuid.uuid4())[:8]

        outtmpl = os.path.join(DOWNLOAD_DIR, f"{job_id}.%(ext)s")

        ydl_opts = get_yt_dlp_options(
            outtmpl=outtmpl,
            progress_hooks=[yt_progress_hook],
            quiet=False,
            verbose=True,
            no_warnings=False,
            # Prefer FFmpeg for HLS instead of yt-dlp's native fragment downloader.
            hls_prefer_native=False,
            # Stop at the first missing fragment so the real failure is visible.
            skip_unavailable_fragments=False,
        )
        
        if ffmpeg:
            ydl_opts['ffmpeg_location'] = os.path.dirname(ffmpeg)

        if sel_type == "audio":
            ydl_opts['format'] = sel_fmt or "bestaudio/best"
            if ffmpeg:
                ydl_opts['postprocessors'] = [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': '192',
                }]
        else:
            if sel_needs_merge and ffmpeg:
                audio_format_id = sel_merge_audio_fmt or "bestaudio"
                ydl_opts['format'] = f"{sel_fmt}+{audio_format_id}"
                ydl_opts['merge_output_format'] = "mp4/mkv"
            else:
                ydl_opts['format'] = sel_fmt
                if ffmpeg and not sel_mp4_compatible:
                    ydl_opts['remuxvideo'] = f"{sel_ext}>mkv"

        with st.spinner("Preparing PO Token support and stream..."):
            try:
                setup_bgutil_pot_provider()
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    download_info = ydl.extract_info(url_input, download=True)
                final_path = download_info.get("filepath") if isinstance(download_info, dict) else None
                if not final_path or not os.path.isfile(final_path):
                    media_extensions = {
                        ".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi", ".flv",
                        ".mp3", ".m4a", ".opus", ".ogg", ".wav", ".flac",
                    }
                    candidates = [
                        os.path.join(DOWNLOAD_DIR, file_name)
                        for file_name in os.listdir(DOWNLOAD_DIR)
                        if file_name.startswith(f"{job_id}.")
                        and file_name.count(".") == 1
                        and os.path.splitext(file_name)[1].lower() in media_extensions
                        and os.path.isfile(os.path.join(DOWNLOAD_DIR, file_name))
                    ]
                    if len(candidates) == 1:
                        final_path = candidates[0]
                        
                if final_path and os.path.isfile(final_path):
                    final_ext = os.path.splitext(final_path)[1].lstrip(".")
                    final_filename = f"{filename_base}.{final_ext}"
                    st.success("✅ Download processing complete!")
                    
                    with open(final_path, "rb") as file:
                        st.download_button(
                            label="📥 Save File to Computer",
                            data=file,
                            file_name=final_filename,
                            mime="application/octet-stream"
                        )
                else:
                    st.error("The download completed, but the app could not identify its output file.")
            except Exception as e:
                error_message = clean_error_message(e)
                if "HTTP Error 403" in error_message:
                    st.error("The source denied the media download request (HTTP 403).")
                    st.info(
                        "The app found the available formats, but the server refused the actual media request. "
                        "This can be caused by a temporary YouTube/network restriction or a yt-dlp compatibility issue. "
                        "Try again later or test the same URL with yt-dlp from a different network. "
                        "Repeated retries from the same connection are unlikely to help."
                    )
                    st.caption(error_message)
                elif "The downloaded file is empty" in error_message:
                    st.error("No media data was received for the selected format.")
                    st.info(
                        "Try another quality or format. If all options fail on Streamlit Cloud "
                        "but work locally, the hosted server cannot retrieve the media segments."
                    )
                    st.caption(error_message)
                else:
                    st.error(f"Download failed: {error_message}")
            finally:
                st.session_state.start_dl = False
