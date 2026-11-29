from app.omr.musicxml import parse_musicxml
from app.omr.midi_writer import result_to_midi
import mido, io

XML = b"""<?xml version="1.0"?>
<score-partwise version="3.1"><part-list><score-part id="P1"/></part-list>
<part id="P1">
 <measure number="1">
  <attributes><divisions>2</divisions><key><fifths>1</fifths></key><time><beats>3</beats><beat-type>4</beat-type></time><staves>2</staves></attributes>
  <direction><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>90</per-minute></metronome></direction-type><sound tempo="90"/></direction>
  <direction><direction-type><dynamics><f/></dynamics></direction-type></direction>
  <note><pitch><step>F</step><alter>1</alter><octave>4</octave></pitch><duration>6</duration><tie type="start"/><staff>1</staff></note>
  <note><chord/><pitch><step>A</step><octave>4</octave></pitch><duration>6</duration><staff>1</staff></note>
  <backup><duration>6</duration></backup>
  <note><pitch><step>G</step><octave>2</octave></pitch><duration>6</duration><staff>2</staff></note>
 </measure>
 <measure number="2">
  <note><pitch><step>F</step><alter>1</alter><octave>4</octave></pitch><duration>4</duration><tie type="stop"/><staff>1</staff></note>
  <note><grace/><pitch><step>C</step><octave>5</octave></pitch><staff>1</staff></note>
  <note><pitch><step>E</step><octave>4</octave></pitch><duration>2</duration><staff>1</staff></note>
 </measure>
</part></score-partwise>"""


def test_parse_basic():
    r = parse_musicxml(XML)
    by = {(n.midi, n.staff): n for n in r.notes}
    assert (66, 0) in by and (69, 0) in by and (43, 1) in by and (64, 0) in by
    fs = by[(66, 0)]
    assert fs.start_beat == 0 and abs(fs.duration_beats - 5.0) < 1e-6  # tied: 3 beats + 2 beats
    assert fs.velocity == 112
    assert by[(64, 0)].start_beat == 5.0  # measure 2 starts at beat 3; tied F# takes 2 beats
    assert r.tempos[0] == (0.0, 90.0) and r.tempo_source == "detected"
    assert r.time_signatures[0] == (0.0, 3, 4)
    assert r.key_fifths == 1
    assert any("grace" in w for w in r.warnings)
    assert len(r.measures) == 2 and not r.supports_highlight


def test_midi_roundtrip():
    r = parse_musicxml(XML)
    mid = mido.MidiFile(file=io.BytesIO(result_to_midi(r)))
    notes = [m for t in mid.tracks for m in t if m.type == "note_on"]
    assert len(notes) == len(r.notes)
