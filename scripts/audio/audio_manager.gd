extends Node
## Autoload "Audio": música, sons de interface e volume geral.
## Os barramentos estão em res://default_bus_layout.tres.

const DIR := "res://assets/audio/"

var _music := AudioStreamPlayer.new()
var _voices: Array[AudioStreamPlayer] = []
var _next := 0
## Sem tela (testes) não há quem ouça; tocar só deixaria o motor de áudio com sobras ao sair.
var silent := DisplayServer.get_name() == "headless"


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	var track := load(DIR + "music.ogg") as AudioStreamOggVorbis
	track.loop = true
	_music.stream = track
	_music.bus = &"Music"
	add_child(_music)
	for i in 3:
		var voice := AudioStreamPlayer.new()
		voice.bus = &"SFX"
		add_child(voice)
		_voices.append(voice)
	Settings.changed.connect(apply_volume)
	apply_volume()
	start_music()


func _exit_tree() -> void:
	_music.stop()


## Para testes e capturas: nada toca (e nada fica preso no motor de áudio ao sair).
func silence() -> void:
	silent = true
	_music.stop()


func start_music() -> void:
	if not silent and not _music.playing:
		_music.play()


func apply_volume() -> void:
	AudioServer.set_bus_volume_db(0, linear_to_db(maxf(Settings.volume, 0.0001)))


## Toca um som curto de interface: ui_click, beep, go ou record.
func play(sound: StringName) -> void:
	var voice := _voices[_next]
	_next = (_next + 1) % _voices.size()
	voice.stream = load(DIR + sound + ".wav")
	if not silent:
		voice.play()
