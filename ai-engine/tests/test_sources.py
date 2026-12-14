import datetime

import pytest

from smartdump_ai.acquisition.base import SourceMeta
from smartdump_ai.acquisition.file_source import FileSource, SimulationSource
from ai_test_support import T0


def test_file_source_yields_frames_with_utc_capture_ts_and_recorded_label(tiny_video):
    with FileSource(tiny_video, start_time=T0) as src:
        frames = list(src.frames())
    assert len(frames) == 20
    assert all(f.meta.source_type == "recorded_video" for f in frames)
    assert frames[0].capture_ts == T0
    assert frames[10].capture_ts == T0 + datetime.timedelta(seconds=1.0)      # idx 10 @ 10 fps
    assert frames[0].capture_ts.tzinfo is not None
    assert frames[0].image.shape == (120, 160, 3)


def test_simulation_source_is_always_labelled_simulation(tiny_video):
    with SimulationSource(tiny_video) as src:
        assert src.meta.source_type == "simulation"
        assert {f.meta.source_type for f in src.frames()} == {"simulation"}


def test_frame_sampling(tiny_video):
    with FileSource(tiny_video, sample_every=5, start_time=T0) as src:
        idx = [f.index for f in src.frames()]
    assert idx == [0, 5, 10, 15]


def test_missing_file_and_bad_args(tmp_path, tiny_video):
    with pytest.raises(FileNotFoundError):
        FileSource(tmp_path / "nope.mp4").open()
    with pytest.raises(ValueError):
        FileSource(tiny_video, sample_every=0)


def test_invalid_source_type_rejected():
    import uuid
    with pytest.raises(ValueError):
        SourceMeta(uuid.uuid4(), "webcam", "x", 25.0, 10, 10)
