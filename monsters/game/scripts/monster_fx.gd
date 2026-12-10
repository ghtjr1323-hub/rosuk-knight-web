extends Node
## 몬스터 세션 추가분 (빌드 패치). project 설정의 자동 실행(autoload) 스크립트.
## 기존 코드는 건드리지 않고, 맵 위 몬스터를 살펴 필요한 표시만 더한다.
##  - 가시멧돼지가 앞발을 긁는 동안(WIND) 돌진 예고 표시 (charge_tell.gd)
## 몬스터 처리가 끝난 뒤 같은 프레임에 읽도록 process_priority를 크게 둔다.
## 그래서 준비가 끝나거나(돌진 시작), 끊기거나(기절), 죽으면 그 프레임에 바로 지운다.

const ChargeTell = preload("res://scripts/charge_tell.gd")
const KINDS := ['boar']   # 우선 멧돼지 돌진만

var tells := {}        # 몬스터 instance id -> 예고 노드
var wind_state := -1   # enemy.gd의 WIND 상태 값


func _ready() -> void:
	process_priority = 1000


func _process(_delta: float) -> void:
	var world = G.world
	if world == null or not is_instance_valid(world) or world.ents == null:
		_clear()
		return
	var seen := {}
	for e in world.ents.get_children():
		if not ('df' in e) or not ('kind' in e) or not (e.kind in KINDS):
			continue
		if wind_state < 0:
			wind_state = int(e.get_script().get_script_constant_map().get('WIND', 2))
		if e.dead or e.state != wind_state:
			continue
		var id: int = e.get_instance_id()
		seen[id] = true
		var t = tells.get(id)
		if t == null or not is_instance_valid(t):
			t = ChargeTell.new()
			t.seed_id = id
			world.gfx.add_child(t)
			tells[id] = t
		t.sync(e)
	for id in tells.keys():
		if not seen.has(id):
			var t = tells[id]
			if is_instance_valid(t):
				t.queue_free()
			tells.erase(id)


func _clear() -> void:
	for t in tells.values():
		if is_instance_valid(t):
			t.queue_free()
	tells.clear()
