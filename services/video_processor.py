"""Video processing: read frames, run the analysis pipeline, annotate, write H.264 MP4."""
import shutil
import subprocess
from pathlib import Path

import cv2

from services.analyzer import SessionAnalyzer


def _ffmpeg_binary():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:  # bundled binary, installed with requirements.txt
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def convert_to_h264(src: Path, dst: Path):
    """Convert a video to browser-compatible H.264 MP4 using FFmpeg."""
    ffmpeg = _ffmpeg_binary()
    if ffmpeg is None:
        raise RuntimeError("FFmpeg not found. Install FFmpeg or `pip install imageio-ffmpeg`.")
    cmd = [
        ffmpeg, "-y", "-loglevel", "error", "-i", str(src),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
        "-movflags", "+faststart", "-an", str(dst),
    ]
    subprocess.run(cmd, check=True)


class VideoProcessor:
    def __init__(self, model_artifact, model_key="", body_weight_kg=70.0):
        self.analyzer = SessionAnalyzer(model_artifact, model_key, body_weight_kg=body_weight_kg)

    def process(self, input_path: Path, output_path: Path):
        """Analyse input_path and write the annotated H.264 video to output_path.

        Returns the session summary dictionary.
        """
        cap = cv2.VideoCapture(str(input_path))
        if not cap.isOpened():
            raise ValueError("Could not open the uploaded video.")
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        temp_path = output_path.with_suffix(".tmp.avi")
        writer = cv2.VideoWriter(str(temp_path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (width, height))

        index = 0
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                result = self.analyzer.process(frame, index / fps)
                writer.write(self.analyzer.annotate(frame, result))
                index += 1
        finally:
            cap.release()
            writer.release()
            self.analyzer.close()

        try:
            convert_to_h264(temp_path, output_path)
        finally:
            temp_path.unlink(missing_ok=True)

        return self.analyzer.summary(duration=index / fps if fps else 0)
