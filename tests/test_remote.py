import queue
import threading
import time

from frame import remote

T = 300  # us


def frame_edges(code: int, start: int = 0) -> list[tuple[int, int]]:
    """(tick in us, level after the edge) for sync and 24 bits, then the next sync's rising edge."""
    t, edges = start, [(start, 1)]
    t += T
    edges.append((t, 0))  # sync high ends
    t += 31 * T
    edges.append((t, 1))  # sync low ends
    for i in reversed(range(remote.BITS)):
        high, low = (3, 1) if code >> i & 1 else (1, 3)
        t += high * T
        edges.append((t, 0))
        t += low * T
        edges.append((t, 1))
    return edges


def decode(edges) -> list[int]:
    decoder = remote.Decoder()
    return [c for tick, level in edges if (c := decoder.edge(tick, level)) is not None]


def test_decoder_reads_code_and_ignores_noise():
    noise = [(i * 37, i % 2) for i in range(1, 200)]
    start = noise[-1][0] + 20000
    assert decode(noise + frame_edges(133857, start)) == [133857]


def test_decoder_drops_truncated_frame():
    assert decode(frame_edges(133857)[:30]) == []


def press(frames: queue.Queue, at: float, length: float = 0.1) -> threading.Timer:
    """Put a frame every 20 ms for `length` seconds, starting `at` seconds from now."""

    def run():
        end = time.monotonic() + length
        while time.monotonic() < end:
            frames.put(None)
            time.sleep(0.02)

    timer = threading.Timer(at, run)
    timer.start()
    return timer


def next_click(frames: queue.Queue) -> int:
    return next(remote.clicks(frames, press_gap=0.06, double_window=0.15))


def test_one_press_is_a_single_click():
    frames: queue.Queue = queue.Queue()
    press(frames, 0)
    assert next_click(frames) == 1


def test_two_presses_are_a_double_click():
    frames: queue.Queue = queue.Queue()
    press(frames, 0)
    press(frames, 0.2)
    assert next_click(frames) == 2
