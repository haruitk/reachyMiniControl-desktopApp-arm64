"""Serve BGR frames from Ubuntu's OpenCV to the isolated Reachy SDK."""
import sys

import cv2


def serve(device, requests, output):
    capture = cv2.VideoCapture(device, cv2.CAP_V4L2)
    try:
        if not capture.isOpened():
            raise RuntimeError(f'Could not open {device}. Close any other camera viewer.')
        for request in requests:
            width, height = map(int, request.split())
            ok, image = capture.read()
            if not ok:
                raise RuntimeError(f'{device} opened but returned no image.')
            if (image.shape[1], image.shape[0]) != (width, height):
                image = cv2.resize(image, (width, height))
            output.write(image.tobytes())
            output.flush()
    finally:
        capture.release()


if __name__ == '__main__':
    try:
        serve(sys.argv[1], sys.stdin.buffer, sys.stdout.buffer)
    except BrokenPipeError:
        pass
    except Exception as exc:
        sys.exit(str(exc))
