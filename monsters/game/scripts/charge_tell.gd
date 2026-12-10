extends Node2D
## 가시멧돼지 돌진 예고. monster_fx.gd가 앞발 긁기(WIND) 동안 매 프레임 sync()를 부른다.
##
## 진행률은 몬스터 자신의 st_t / wind를 그대로 쓴다. 따로 타이머를 두지 않는다.
## 범위는 실제 판정과 같다. enemy.gd ATK는 돌진 중 매 프레임
## "몸 중심 + 방향*4" 에서 reach(= 몸 반지름 + 주인공 반지름 + 10) 안에 주인공이 있으면 때린다.
## 그래서 위험 범위는 그 점이 지나가는 선분을 reach만큼 두른 캡슐 모양이다.
## 돌진 거리도 ATK와 같은 식(같은 속도, world.move, 35% 미만 이동이면 충돌)으로
## 미리 돌려 구하므로 벽에 막히는 거리까지 같다.
##
## 그리는 것 (모두 월드 정수 픽셀 위, 지면 효과 층):
##   얇은 붉은 경계선 1px + 바깥 어두운 받침 1px, 안쪽으로 옅어지는 붉은 테,
##   아주 옅은 안쪽 색, 짧은 긁힘 몇 개.
##   0~85%: 양쪽 경계선을 따라 밝은 하이라이트가 발밑에서 도달점까지 한 번 지나감.
##   85~100%: 경계선 전체가 짧게 한 번 밝아짐.

const C_BACK := Color8(0x57, 0x1d, 0x2c)
const C_LINE := Color8(0xf8, 0x49, 0x3f)
const C_HI := Color8(0xff, 0xcb, 0x91)
const C_IN := Color8(0xad, 0x25, 0x36)
const FILL_A := 0.07
const RIM_A := [0.16, 0.11, 0.07, 0.04, 0.02]   # 경계선 안쪽 1~5px
const LINE_A := 1.0
const BACK_A := 0.85
const SCRATCH_A := 0.32
const GLINT_END := 0.85
const GLINT_LEN := 16.0   # 하이라이트 길이 (앞 4px는 가장 밝고 뒤로 옅어짐)
const SIM_DT := 1.0 / 60.0

var seed_id := 0

var _key := ""
var _a := Vector2.ZERO     # 판정 선분 시작 (몸 중심 + 방향*4)
var _b := Vector2.ZERO     # 판정 선분 끝 (돌진이 멈추는 곳 + 방향*4)
var _r := 0.0
var _len := 0.0
var _dir := Vector2.RIGHT
var _ring := PackedVector2Array()     # 매끈한 캡슐 외곽 (안쪽 색)
var _rims := []                       # 안쪽 테 외곽들
var _line := []                       # 경계선 픽셀 [Vector2i]
var _back := []                       # 받침 픽셀
var _scratch := []                    # 긁힘 픽셀
var _sides := [[], []]                # 양쪽 직선 경계선: [[Vector2i, s], ...] (s = 시작에서 거리)
var _p := 0.0

var _flash := Node2D.new()
var _glint := Node2D.new()


func _ready() -> void:
	add_child(_flash)
	add_child(_glint)
	_flash.draw.connect(_draw_flash)
	_glint.draw.connect(_draw_glint)
	_flash.modulate.a = 0.0


func sync(e) -> void:
	var df: Dictionary = e.df
	_p = clampf(e.st_t / df.wind, 0.0, 1.0)
	var pr: float = G.player.radius if G.player != null else 5.0
	var r: float = e.radius + pr + 10.0
	var dir: Vector2 = e.atk_dir
	var start: Vector2 = e.position
	var key := "%d,%d,%.4f,%.2f" % [roundi(start.x * 4.0), roundi(start.y * 4.0), dir.angle(), r]
	if key != _key:
		_key = key
		_dir = dir
		_r = r
		var dist := _charge_dist(start, dir, df, e.radius)
		_a = start + dir * 4.0
		_b = _a + dir * dist
		_len = dist
		_build()
		queue_redraw()
		_flash.queue_redraw()
	var f := 0.0
	if _p >= GLINT_END:
		var u := (_p - GLINT_END) / (1.0 - GLINT_END)
		f = u / 0.3 if u < 0.3 else maxf(0.0, 1.0 - (u - 0.3) / 0.55)
	_flash.modulate.a = f
	_glint.queue_redraw()


## enemy.gd ATK 상태를 그대로 따라 돌려 실제로 멈추는 거리를 구한다.
func _charge_dist(start: Vector2, dir: Vector2, df: Dictionary, rad: float) -> float:
	var w = G.world
	var pos := start
	var t := 0.0
	var atk: float = df.atk
	var aspd: float = df.aspd
	for _i in range(int(ceil(atk / SIM_DT)) + 2):
		t += SIM_DT
		# enemy.gd와 같은 식: 돌진형('charge')은 끝까지 같은 속도, 아니면 점점 느려진다
		var sp := aspd * (1.0 if df.get('charge', false) else 1.0 - (t / atk) * 0.7)
		var before := pos
		pos = w.move(pos, dir * sp * SIM_DT, rad)
		if pos.distance_to(before) < sp * SIM_DT * 0.35:
			break
		if t >= atk:
			break
	return maxf(0.0, (pos - start).dot(dir))


func _seg_dist(p: Vector2) -> float:
	return p.distance_to(Geometry2D.get_closest_point_to_segment(p, _a, _b))


## 캡슐 외곽을 따라가는 점들. 이쪽 직선, 앞쪽 반원, 반대편 직선, 뒤쪽 반원 순서.
## 각 점: [위치, 구간(0..3), 시작에서 거리]
func _outline_points(rad: float, step: float) -> Array:
	var n := Vector2(-_dir.y, _dir.x)
	var out := []
	var steps := maxi(1, int(ceil(_len / step)))
	for i in range(steps + 1):
		var s := _len * i / steps
		out.append([_a + n * rad + _dir * s, 0, s])
	var arc := maxi(4, int(ceil(PI * rad / step)))
	for i in range(1, arc):
		var ang := n.angle() - PI * i / arc
		out.append([_b + Vector2.from_angle(ang) * rad, 1, _len])
	for i in range(steps + 1):
		var s := _len * (steps - i) / steps
		out.append([_a - n * rad + _dir * s, 2, s])
	for i in range(1, arc):
		var ang := (-n).angle() - PI * i / arc
		out.append([_a + Vector2.from_angle(ang) * rad, 3, 0.0])
	return out


func _poly(rad: float) -> PackedVector2Array:
	var pts := PackedVector2Array()
	for o in _outline_points(rad, 2.0):
		pts.append(o[0])
	return pts


func _build() -> void:
	_ring = _poly(_r - 0.5)
	_rims = []
	for i in range(RIM_A.size()):
		var pts := _poly(_r - 1.0 - i)
		pts.append(pts[0])
		_rims.append(pts)
	# 경계선: 외곽을 잘게 훑어 픽셀로 바꾸고, 1px로 이어지도록 L자 모서리 픽셀을 뺀다
	var pix := []
	for o in _outline_points(_r, 0.25):
		var q := Vector2i(floori(o[0].x), floori(o[0].y))
		if pix.is_empty() or pix[-1][0] != q:
			pix.append([q, o[1], o[2]])
	if pix.size() > 1 and pix[0][0] == pix[-1][0]:
		pix.pop_back()
	# 마지막으로 남긴 픽셀과 다음 픽셀이 이미 대각선으로 맞닿아 있을 때만 뺀다 (연달아 빼서 틈이 생기지 않게)
	var thin := []
	var n := pix.size()
	for i in range(n):
		if thin.is_empty() or i == n - 1:
			thin.append(pix[i])
			continue
		var pv: Vector2i = thin[-1][0]
		var nx: Vector2i = pix[i + 1][0]
		var d := nx - pv
		if maxi(absi(d.x), absi(d.y)) == 1:
			continue
		thin.append(pix[i])
	_line = []
	_sides = [[], []]
	var on := {}
	for t in thin:
		_line.append(t[0])
		on[t[0]] = true
		if t[1] == 0:
			_sides[0].append([t[0], t[2]])
		elif t[1] == 2:
			_sides[1].append([t[0], t[2]])
	# 받침: 경계선 바로 바깥 4방향 이웃
	_back = []
	var seen := {}
	for q in _line:
		for dv in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
			var b: Vector2i = q + dv
			if on.has(b) or seen.has(b):
				continue
			if _seg_dist(Vector2(b) + Vector2(0.5, 0.5)) > _r + 0.5:
				seen[b] = true
				_back.append(b)
	# 긁힘: 양쪽 다르게(비대칭), 경계선 안쪽 3~8px, 진행 방향으로 3~5px
	_scratch = []
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_id
	var nn := Vector2(-_dir.y, _dir.x)
	for side in [1.0, -1.0]:
		var cnt := rng.randi_range(2, 4)
		for _i in range(cnt):
			var s := rng.randf_range(14.0, maxf(15.0, _len - 10.0))
			var inset := rng.randf_range(3.0, 8.0)
			var ln := rng.randf_range(3.0, 5.0)
			if s > _len:
				continue
			var p0: Vector2 = _a + nn * float(side) * (_r - inset) + _dir * s
			var last := Vector2i(-99999, -99999)
			var k := 0.0
			while k <= ln:
				var q := Vector2i(floori(p0.x + _dir.x * k), floori(p0.y + _dir.y * k))
				if q != last and not on.has(q):
					_scratch.append(q)
					last = q
				k += 0.5


## 같은 줄에서 이어진 픽셀은 사각형 하나로 그린다
func _rects(list: Array, col: Color, item: CanvasItem) -> void:
	var rows := {}
	for q in list:
		if not rows.has(q.y):
			rows[q.y] = []
		rows[q.y].append(q.x)
	for y in rows:
		var xs: Array = rows[y]
		xs.sort()
		var x0: int = xs[0]
		var px: int = xs[0]
		for i in range(1, xs.size() + 1):
			var x: int = xs[i] if i < xs.size() else 2147483647
			if x == px or x == px + 1:
				px = x
				continue
			item.draw_rect(Rect2(x0, y, px - x0 + 1, 1), col)
			x0 = x
			px = x


func _draw() -> void:
	if _ring.size() < 3:
		return
	draw_colored_polygon(_ring, Color(C_IN, FILL_A))
	for i in range(_rims.size()):
		draw_polyline(_rims[i], Color(C_IN, RIM_A[i]), 1.0)
	_rects(_back, Color(C_BACK, BACK_A), self)
	_rects(_scratch, Color(C_LINE, SCRATCH_A), self)
	_rects(_line, Color(C_LINE, LINE_A), self)


func _draw_flash() -> void:
	# 경계선은 밝은 색, 어두운 받침은 붉게 바뀌어 테두리 전체가 한 번 굵고 밝게 빛난다 (안쪽은 그대로)
	_rects(_back, C_LINE, _flash)
	_rects(_line, C_HI, _flash)


func _draw_glint() -> void:
	if _p >= GLINT_END + 0.06:
		return
	var u := clampf(_p / GLINT_END, 0.0, 1.0)
	var head := (_len + 2.0) * (u * u * (3.0 - 2.0 * u))
	var fade := 1.0 if _p < GLINT_END else 1.0 - (_p - GLINT_END) / 0.06
	for side in _sides:
		for it in side:
			var s: float = it[1]
			if s <= head and s >= head - GLINT_LEN:
				var a := minf(1.0, (1.0 - (head - s) / GLINT_LEN) * 1.35) * fade
				_glint.draw_rect(Rect2(it[0].x, it[0].y, 1, 1), Color(C_HI, a))
