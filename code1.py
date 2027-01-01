import subprocess
import sys
import yt_dlp
import shutil

st.write("Python:", sys.version)
st.write("yt-dlp:", yt_dlp.version.__version__)

deno_path = shutil.which("deno")
st.write("Deno path:", deno_path)

if deno_path:
    result = subprocess.run(
        [deno_path, "--version"],
        capture_output=True,
        text=True
    )
    st.code(result.stdout)
else:
    st.error("Deno is not available in PATH")

st.write("FFmpeg:", shutil.which("ffmpeg"))