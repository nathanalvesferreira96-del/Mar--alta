class_name PauseMenu
extends Control
## Menu de pausa: continuar, reiniciar, controles, câmera, qualidade, som e sair.

signal resume_requested
signal restart_requested
signal quit_requested

var _labels: Dictionary[StringName, Button] = {}


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	set_anchors_preset(Control.PRESET_FULL_RECT)
	var shade := ColorRect.new()
	shade.color = Color(0.02, 0.03, 0.06, 0.72)
	shade.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(shade)
	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(center)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 8)
	center.add_child(box)
	var title := Label.new()
	title.text = "PAUSA"
	title.add_theme_font_size_override("font_size", 40)
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	box.add_child(title)
	_add(box, &"resume", "Continuar", func() -> void: resume_requested.emit())
	_add(box, &"restart", "Reiniciar corrida", func() -> void: restart_requested.emit())
	_add(box, &"steering", "", Settings.cycle_steering)
	_add(box, &"invert", "", func() -> void:
		Settings.invert_tilt = not Settings.invert_tilt
		Settings.save())
	_add(box, &"camera", "", func() -> void:
		Settings.camera = (Settings.camera + 1) % Settings.CAMERA_NAMES.size()
		Settings.save())
	_add(box, &"quality", "", func() -> void:
		Settings.quality = 1 - Settings.quality
		Settings.save())
	_add(box, &"fps", "", func() -> void:
		Settings.show_fps = not Settings.show_fps
		Settings.save())
	_add(box, &"volume", "", func() -> void:
		Settings.volume = 0.0 if Settings.volume >= 0.99 else minf(1.0, Settings.volume + 0.2)
		Settings.save())
	_add(box, &"quit", "Voltar ao festival", func() -> void: quit_requested.emit())
	Settings.changed.connect(_refresh)
	_refresh()
	visibility_changed.connect(func() -> void:
		if visible:
			_labels[&"resume"].grab_focus())


func _add(box: Container, key: StringName, text: String, action: Callable) -> void:
	var button := Button.new()
	button.text = text
	button.custom_minimum_size = Vector2(380, 54)
	button.add_theme_font_size_override("font_size", 22)
	button.pressed.connect(func() -> void: Audio.play(&"ui_click"))
	button.pressed.connect(action)
	box.add_child(button)
	_labels[key] = button


func _refresh() -> void:
	_labels[&"steering"].text = "Direção: %s" % Settings.STEERING_NAMES[Settings.steering]
	_labels[&"invert"].text = "Inverter inclinação: %s" % ("sim" if Settings.invert_tilt else "não")
	_labels[&"invert"].visible = Settings.steering == "tilt"
	_labels[&"camera"].text = "Câmera: %s" % Settings.CAMERA_NAMES[Settings.camera]
	_labels[&"quality"].text = "Gráficos: %s" % ("alta qualidade" if Settings.quality == 1 else "desempenho")
	_labels[&"fps"].text = "Mostrar FPS: %s" % ("sim" if Settings.show_fps else "não")
	_labels[&"volume"].text = "Volume: %d%%" % roundi(Settings.volume * 100.0)
