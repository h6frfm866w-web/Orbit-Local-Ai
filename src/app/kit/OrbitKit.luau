--!strict
-- OrbitKit: ready-made building blocks for Roblox games made with Nyvorra.
-- Lives in ReplicatedStorage. Use it from any server Script:
--   local Kit = require(game:GetService("ReplicatedStorage"):WaitForChild("OrbitKit"))

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")
local DataStoreService = game:GetService("DataStoreService")

local IS_SERVER = RunService:IsServer()

local Kit = {}
Kit.version = "3.0"

--------------------------------------------------------------------------------
-- Remote used for on-screen messages (OrbitKitClient listens to it)
--------------------------------------------------------------------------------
local function getRemote(): RemoteEvent
	local existing = ReplicatedStorage:FindFirstChild("OrbitKitRemote")
	if existing and existing:IsA("RemoteEvent") then
		return existing
	end
	if IS_SERVER then
		local r = Instance.new("RemoteEvent")
		r.Name = "OrbitKitRemote"
		r.Parent = ReplicatedStorage
		return r
	end
	return ReplicatedStorage:WaitForChild("OrbitKitRemote") :: RemoteEvent
end

local remote = getRemote()

local function serverOnly(name: string)
	if not IS_SERVER then
		error("Kit." .. name .. " only works in a server Script", 3)
	end
end

--------------------------------------------------------------------------------
-- Building
--------------------------------------------------------------------------------
export type PartProps = {
	size: Vector3?,
	position: Vector3?,
	cframe: CFrame?,
	color: Color3?,
	material: Enum.Material?,
	name: string?,
	parent: Instance?,
	anchored: boolean?,
	canCollide: boolean?,
	transparency: number?,
	reflectance: number?,
	shape: string?, -- "Block" (default), "Ball", "Cylinder" or "Wedge"
}

-- Makes a part. Anchored by default. Example:
--   Kit.part({ size = Vector3.new(10, 1, 10), position = Vector3.new(0, 5, 0), color = Color3.fromRGB(255, 0, 0) })
function Kit.part(props: PartProps | { [string]: any } | nil): BasePart
	local p: PartProps = (props or {}) :: any
	local part: BasePart
	if p.shape == "Wedge" then
		part = Instance.new("WedgePart")
	else
		local block = Instance.new("Part")
		if p.shape == "Ball" then
			block.Shape = Enum.PartType.Ball
		elseif p.shape == "Cylinder" then
			block.Shape = Enum.PartType.Cylinder
		end
		part = block
	end
	part.Name = p.name or "Part"
	part.Size = p.size or Vector3.new(4, 1, 4)
	if p.cframe then
		part.CFrame = p.cframe
	elseif p.position then
		part.Position = p.position
	end
	part.Anchored = if p.anchored == nil then true else p.anchored
	part.CanCollide = if p.canCollide == nil then true else p.canCollide
	part.Color = p.color or Color3.fromRGB(163, 162, 165)
	part.Material = p.material or Enum.Material.SmoothPlastic
	part.Transparency = p.transparency or 0
	part.Reflectance = p.reflectance or 0
	part.TopSurface = Enum.SurfaceType.Smooth
	part.BottomSurface = Enum.SurfaceType.Smooth
	part.Parent = p.parent or workspace
	return part
end

function Kit.model(name: string, parent: Instance?): Model
	local m = Instance.new("Model")
	m.Name = name
	m.Parent = parent or workspace
	return m
end

function Kit.folder(name: string, parent: Instance?): Folder
	local f = Instance.new("Folder")
	f.Name = name
	f.Parent = parent or workspace
	return f
end

-- A flat road from point a to point b (y = ground height). Returns the road part.
function Kit.road(a: Vector3, b: Vector3, width: number?, parent: Instance?): BasePart
	local w = width or 24
	local flatA = Vector3.new(a.X, a.Y, a.Z)
	local flatB = Vector3.new(b.X, a.Y, b.Z)
	local length = (flatB - flatA).Magnitude
	local mid = (flatA + flatB) / 2
	local cf = CFrame.lookAt(mid + Vector3.new(0, 0.1, 0), flatB + Vector3.new(0, 0.1, 0))
	local road = Kit.part({
		name = "Road",
		size = Vector3.new(w, 0.2, length + w),
		cframe = cf,
		color = Color3.fromRGB(45, 45, 50),
		material = Enum.Material.Asphalt,
		parent = parent,
	})
	Kit.part({
		name = "Line",
		size = Vector3.new(0.6, 0.05, length),
		cframe = cf * CFrame.new(0, 0.12, 0),
		color = Color3.fromRGB(255, 205, 40),
		material = Enum.Material.Neon,
		canCollide = false,
		parent = road,
	})
	return road
end

-- A ramp. position is the middle of the ramp, angle in degrees (try 15 to 25).
function Kit.ramp(position: Vector3, size: Vector3?, angle: number?, color: Color3?, parent: Instance?): BasePart
	local s = size or Vector3.new(16, 1, 30)
	local a = math.rad(angle or 18)
	return Kit.part({
		name = "Ramp",
		size = s,
		cframe = CFrame.new(position) * CFrame.Angles(a, 0, 0),
		color = color or Color3.fromRGB(255, 140, 40),
		material = Enum.Material.Metal,
		parent = parent,
	})
end

-- A simple building with windows. position is the middle of its base on the ground.
function Kit.building(position: Vector3, size: Vector3?, color: Color3?, parent: Instance?): Model
	local s = size or Vector3.new(30, 50, 30)
	local m = Kit.model("Building", parent)
	Kit.part({
		name = "Body",
		size = s,
		position = position + Vector3.new(0, s.Y / 2, 0),
		color = color or Color3.fromRGB(120, 125, 140),
		material = Enum.Material.Concrete,
		parent = m,
	})
	local floors = math.max(1, math.floor(s.Y / 10))
	for f = 1, floors do
		local y = position.Y + (f - 0.5) * (s.Y / floors)
		for _, side in { 1, -1 } do
			Kit.part({
				name = "Windows",
				size = Vector3.new(s.X * 0.8, 3, 0.2),
				position = Vector3.new(position.X, y, position.Z + side * (s.Z / 2 + 0.1)),
				color = Color3.fromRGB(140, 200, 255),
				material = Enum.Material.Glass,
				transparency = 0.2,
				canCollide = false,
				parent = m,
			})
		end
	end
	return m
end

function Kit.tree(position: Vector3, parent: Instance?): Model
	local m = Kit.model("Tree", parent)
	Kit.part({
		name = "Trunk",
		size = Vector3.new(8, 2, 2),
		cframe = CFrame.new(position + Vector3.new(0, 4, 0)) * CFrame.Angles(0, 0, math.rad(90)),
		color = Color3.fromRGB(105, 64, 40),
		material = Enum.Material.Wood,
		shape = "Cylinder",
		parent = m,
	})
	Kit.part({
		name = "Leaves",
		size = Vector3.new(9, 9, 9),
		position = position + Vector3.new(0, 10, 0),
		color = Color3.fromRGB(60, 160, 70),
		material = Enum.Material.Grass,
		shape = "Ball",
		parent = m,
	})
	return m
end

-- Where players appear when they join.
function Kit.spawn(position: Vector3, parent: Instance?): SpawnLocation
	local s = Instance.new("SpawnLocation")
	s.Name = "Spawn"
	s.Size = Vector3.new(8, 1, 8)
	s.Position = position + Vector3.new(0, 0.5, 0)
	s.Anchored = true
	s.Neutral = true
	s.Duration = 0
	s.Color = Color3.fromRGB(90, 200, 120)
	s.Material = Enum.Material.SmoothPlastic
	s.TopSurface = Enum.SurfaceType.Smooth
	s.Parent = parent or workspace
	return s
end

--------------------------------------------------------------------------------
-- Whole worlds: ground, sky, light and scenery in one call
--------------------------------------------------------------------------------
export type WorldOptions = {
	theme: string?, -- "grass" (default), "forest", "city", "desert", "snow", "island", "lava", "space"
	size: number?, -- width of the playable ground in studs (default 800)
	clear: number?, -- radius around the middle kept free of scenery for your game (default 35% of size)
	seed: number?, -- change it to get a different layout of trees and rocks
	time: number?, -- clock time 0-24 (each theme has its own default)
}

-- A rock (a few rough lumps), standing on the ground at position.
function Kit.rock(position: Vector3, size: number?, parent: Instance?): Model
	local s = size or 6
	local m = Kit.model("Rock", parent)
	local rng = Random.new(math.floor(position.X * 7 + position.Z * 13))
	for i = 1, 3 do
		local d = s * rng:NextNumber(0.6, 1)
		Kit.part({
			name = "Stone",
			size = Vector3.new(d * 1.3, d * 0.8, d),
			cframe = CFrame.new(position + Vector3.new(rng:NextNumber(-s, s) * 0.35, d * 0.3, rng:NextNumber(-s, s) * 0.35))
				* CFrame.Angles(rng:NextNumber(-0.3, 0.3), rng:NextNumber(0, math.pi), rng:NextNumber(-0.3, 0.3)),
			color = Color3.fromRGB(110, 108, 104),
			material = Enum.Material.Slate,
			parent = m,
		})
	end
	return m
end

-- A pine tree (snowy = white tips).
function Kit.pine(position: Vector3, height: number?, snowy: boolean?, parent: Instance?): Model
	local h = height or 22
	local m = Kit.model("Pine", parent)
	Kit.part({
		name = "Trunk",
		size = Vector3.new(h * 0.3, 1.6, 1.6),
		cframe = CFrame.new(position + Vector3.new(0, h * 0.15, 0)) * CFrame.Angles(0, 0, math.rad(90)),
		color = Color3.fromRGB(95, 60, 40),
		material = Enum.Material.Wood,
		shape = "Cylinder",
		parent = m,
	})
	for i = 0, 2 do
		local w = h * (0.55 - i * 0.14)
		Kit.part({
			name = "Needles",
			size = Vector3.new(w, h * 0.3, w),
			position = position + Vector3.new(0, h * (0.35 + i * 0.22), 0),
			color = if snowy and i == 2 then Color3.fromRGB(240, 245, 250) else Color3.fromRGB(40, 110, 60),
			material = if snowy and i == 2 then Enum.Material.Snow else Enum.Material.Grass,
			shape = "Ball",
			parent = m,
		})
	end
	return m
end

-- A cactus for desert maps.
function Kit.cactus(position: Vector3, parent: Instance?): Model
	local m = Kit.model("Cactus", parent)
	local green = Color3.fromRGB(70, 140, 70)
	Kit.part({ name = "Stem", size = Vector3.new(12, 2.4, 2.4), cframe = CFrame.new(position + Vector3.new(0, 6, 0)) * CFrame.Angles(0, 0, math.rad(90)), color = green, material = Enum.Material.Grass, shape = "Cylinder", parent = m })
	Kit.part({ name = "Arm", size = Vector3.new(4, 1.6, 1.6), cframe = CFrame.new(position + Vector3.new(1.8, 6, 0)), color = green, material = Enum.Material.Grass, shape = "Cylinder", parent = m })
	Kit.part({ name = "ArmUp", size = Vector3.new(4, 1.6, 1.6), cframe = CFrame.new(position + Vector3.new(3.4, 7.6, 0)) * CFrame.Angles(0, 0, math.rad(90)), color = green, material = Enum.Material.Grass, shape = "Cylinder", parent = m })
	return m
end

-- A race or rally track through a list of points on the ground (y = 0), with smooth corners.
-- options: width (default 30), closed (true = loop back to the start), dirt (true = rally dirt road),
--          parent. Returns the track Model.
export type TrackOptions = { width: number?, closed: boolean?, dirt: boolean?, parent: Instance? }

function Kit.track(points: { Vector3 }, options: TrackOptions?): Model
	local o: TrackOptions = options or {}
	local w = o.width or 30
	local m = Kit.model("Track", o.parent)
	local color = if o.dirt then Color3.fromRGB(125, 92, 60) else Color3.fromRGB(45, 45, 50)
	local material = if o.dirt then Enum.Material.Ground else Enum.Material.Asphalt
	local count = #points
	local last = if o.closed then count else count - 1
	for i = 1, last do
		local a = points[i]
		local b = points[(i % count) + 1]
		local flatB = Vector3.new(b.X, a.Y, b.Z)
		local length = (flatB - a).Magnitude
		if length > 0.5 then
			local cf = CFrame.lookAt((a + flatB) / 2 + Vector3.new(0, 0.1, 0), flatB + Vector3.new(0, 0.1, 0))
			Kit.part({ name = "Road", size = Vector3.new(w, 0.2, length), cframe = cf, color = color, material = material, parent = m })
			if not o.dirt then
				Kit.part({ name = "Line", size = Vector3.new(0.6, 0.05, math.max(0.5, length - w)), cframe = cf * CFrame.new(0, 0.12, 0), color = Color3.fromRGB(255, 205, 40), material = Enum.Material.Neon, canCollide = false, parent = m })
			end
		end
	end
	for i = 1, count do
		if o.closed or (i > 1 and i < count) then
			Kit.part({ name = "Corner", size = Vector3.new(0.2, w, w), cframe = CFrame.new(points[i] + Vector3.new(0, 0.09, 0)) * CFrame.Angles(0, 0, math.rad(90)), color = color, material = material, shape = "Cylinder", parent = m })
		end
	end
	return m
end

local THEMES = {
	grass = { ground = Enum.Material.Grass, edge = Enum.Material.Rock, time = 14, fog = Color3.fromRGB(190, 215, 240) },
	forest = { ground = Enum.Material.LeafyGrass, edge = Enum.Material.Rock, time = 15, fog = Color3.fromRGB(180, 210, 190) },
	city = { ground = Enum.Material.Grass, edge = Enum.Material.Rock, time = 13, fog = Color3.fromRGB(200, 210, 225) },
	desert = { ground = Enum.Material.Sand, edge = Enum.Material.Sandstone, time = 15.5, fog = Color3.fromRGB(240, 215, 170) },
	snow = { ground = Enum.Material.Snow, edge = Enum.Material.Glacier, time = 12, fog = Color3.fromRGB(225, 235, 245) },
	island = { ground = Enum.Material.Sand, edge = Enum.Material.Rock, time = 16, fog = Color3.fromRGB(190, 225, 245) },
	lava = { ground = Enum.Material.Basalt, edge = Enum.Material.CrackedLava, time = 18.5, fog = Color3.fromRGB(120, 60, 40) },
	space = { ground = Enum.Material.Slate, edge = Enum.Material.Slate, time = 0, fog = Color3.fromRGB(20, 20, 40) },
}

-- Builds a good-looking world in one call: terrain ground, hills or mountains around the edge,
-- sky and lighting, and scenery (trees, rocks, buildings, cacti...) that keeps the middle free.
-- Call it first in WorldBuilder, then build your game in the middle. Example:
--   Kit.world({ theme = "desert", size = 800 })
function Kit.world(options: WorldOptions?): Model
	serverOnly("world")
	local o: WorldOptions = options or {}
	local themeName = string.lower(o.theme or "grass")
	local t = THEMES[themeName] or THEMES.grass
	local size = o.size or 800
	local half = size / 2
	local clear = o.clear or size * 0.35
	local rng = Random.new(o.seed or 7)
	local m = Kit.model("World")
	local terrain = workspace.Terrain

	-- The ground is terrain now, so the flat grey Baseplate goes.
	local baseplate = workspace:FindFirstChild("Baseplate")
	if baseplate then
		baseplate:Destroy()
	end
	if themeName == "island" then
		-- sea floor, sea (surface at y = -2), then the island itself
		terrain:FillBlock(CFrame.new(0, -14, 0), Vector3.new(size + 1200, 4, size + 1200), Enum.Material.Sand)
		terrain:FillBlock(CFrame.new(0, -7, 0), Vector3.new(size + 1200, 10, size + 1200), Enum.Material.Water)
		terrain:FillCylinder(CFrame.new(0, -6, 0), 12, half + 60, Enum.Material.Sand)
		terrain:FillCylinder(CFrame.new(0, -6, 0), 12.2, half - 30, Enum.Material.Grass)
	else
		terrain:FillBlock(CFrame.new(0, -8, 0), Vector3.new(size + 400, 16, size + 400), t.ground)
	end
	if themeName == "lava" then
		for _ = 1, 10 do
			local a = rng:NextNumber(0, math.pi * 2)
			local r = rng:NextNumber(clear + 30, half)
			terrain:FillBlock(CFrame.new(math.cos(a) * r, -0.6, math.sin(a) * r), Vector3.new(rng:NextNumber(30, 70), 2, rng:NextNumber(30, 70)), Enum.Material.CrackedLava)
		end
	end
	-- Hills or mountains around the edge (not on islands or in space).
	if themeName ~= "island" and themeName ~= "space" then
		local n = math.floor(size / 40)
		for i = 1, n do
			local a = (i / n) * math.pi * 2
			local r = half + rng:NextNumber(40, 110)
			local radius = rng:NextNumber(50, 95)
			terrain:FillBall(Vector3.new(math.cos(a) * r, rng:NextNumber(-20, 10), math.sin(a) * r), radius, t.edge)
			if themeName == "snow" or themeName == "grass" or themeName == "forest" then
				terrain:FillBall(Vector3.new(math.cos(a) * r, radius * 0.55, math.sin(a) * r), radius * 0.45, if themeName == "snow" then Enum.Material.Snow else Enum.Material.Ground)
			end
		end
	end

	-- Sky and light
	local Lighting = game:GetService("Lighting")
	Lighting.ClockTime = o.time or t.time
	Lighting.Brightness = if themeName == "space" then 1 else 2.5
	Lighting.OutdoorAmbient = if themeName == "space" then Color3.fromRGB(70, 70, 110) else Color3.fromRGB(140, 140, 150)
	Lighting.EnvironmentDiffuseScale = 1
	Lighting.EnvironmentSpecularScale = 1
	if not Lighting:FindFirstChildOfClass("Sky") then
		local sky = Instance.new("Sky")
		sky.StarCount = if themeName == "space" then 5000 else 3000
		sky.Parent = Lighting
	end
	local atmosphere = Lighting:FindFirstChildOfClass("Atmosphere") or Instance.new("Atmosphere")
	atmosphere.Density = if themeName == "space" then 0 else 0.3
	atmosphere.Haze = if themeName == "desert" or themeName == "lava" then 2 else 1
	atmosphere.Color = t.fog
	atmosphere.Decay = t.fog
	atmosphere.Parent = Lighting
	if not Lighting:FindFirstChildOfClass("BloomEffect") then
		local bloom = Instance.new("BloomEffect")
		bloom.Intensity = 0.4
		bloom.Threshold = 1.5
		bloom.Parent = Lighting
	end
	if themeName == "space" then
		workspace.Gravity = 80
	end

	-- Scenery, outside the middle area
	local function spot(): Vector3?
		for _ = 1, 20 do
			local p = Vector3.new(rng:NextNumber(-half, half), 0, rng:NextNumber(-half, half))
			if Vector3.new(p.X, 0, p.Z).Magnitude > clear then
				return p
			end
		end
		return nil
	end
	local amount = math.floor((size / 100) ^ 2 * (if themeName == "forest" then 1.6 else 0.8))
	for _ = 1, amount do
		local p = spot()
		if p then
			if themeName == "desert" then
				if rng:NextNumber() < 0.6 then Kit.cactus(p, m) else Kit.rock(p, rng:NextNumber(4, 10), m) end
			elseif themeName == "snow" then
				if rng:NextNumber() < 0.7 then Kit.pine(p, rng:NextNumber(18, 30), true, m) else Kit.rock(p, rng:NextNumber(4, 9), m) end
			elseif themeName == "city" then
				local hgt = rng:NextNumber(30, 110)
				Kit.building(p, Vector3.new(rng:NextNumber(24, 40), hgt, rng:NextNumber(24, 40)), Color3.fromHSV(rng:NextNumber(), 0.15, rng:NextNumber(0.55, 0.85)), m)
			elseif themeName == "lava" or themeName == "space" then
				Kit.rock(p, rng:NextNumber(5, 14), m)
			elseif themeName == "forest" then
				if rng:NextNumber() < 0.6 then Kit.pine(p, rng:NextNumber(20, 34), false, m) else Kit.tree(p, m) end
			else
				local roll = rng:NextNumber()
				if roll < 0.55 then Kit.tree(p, m) elseif roll < 0.8 then Kit.pine(p, rng:NextNumber(18, 28), false, m) else Kit.rock(p, rng:NextNumber(3, 8), m) end
			end
		end
	end
	return m
end

--------------------------------------------------------------------------------
-- Player stats (leaderboard) and saving
--------------------------------------------------------------------------------
local statDefaults: { [string]: number } = {}

local function leaderstatsOf(player: Player): Folder
	local f = player:FindFirstChild("leaderstats")
	if f and f:IsA("Folder") then
		return f
	end
	local folder = Instance.new("Folder")
	folder.Name = "leaderstats"
	folder.Parent = player
	return folder
end

local function statValue(player: Player, name: string): IntValue
	local folder = leaderstatsOf(player)
	local v = folder:FindFirstChild(name)
	if v and v:IsA("IntValue") then
		return v
	end
	local iv = Instance.new("IntValue")
	iv.Name = name
	iv.Value = statDefaults[name] or 0
	iv.Parent = folder
	return iv
end

-- Gives every player these stats (shown on the leaderboard).
-- Set save = true to keep them between visits (needs the game published, and in Studio:
-- Game Settings > Security > Enable Studio Access to API Services).
--   Kit.setupStats({ Coins = 0, Wins = 0 }, true)
function Kit.setupStats(defaults: { [string]: number }, save: boolean?)
	serverOnly("setupStats")
	for k, v in defaults do
		statDefaults[k] = v
	end
	local store: DataStore? = nil
	if save then
		local ok, result = pcall(function()
			return DataStoreService:GetDataStore("OrbitStats")
		end)
		if ok then
			store = result
		else
			warn("OrbitKit: saving is off (" .. tostring(result) .. ")")
		end
	end

	local function setup(player: Player)
		for name in defaults do
			statValue(player, name)
		end
		local ds = store
		if ds then
			local ok, data = pcall(function()
				return ds:GetAsync("u" .. player.UserId)
			end)
			if ok and type(data) == "table" then
				for name, value in data :: { [string]: any } do
					if type(value) == "number" and defaults[name] ~= nil then
						statValue(player, name).Value = value
					end
				end
			elseif not ok then
				warn("OrbitKit: could not load stats: " .. tostring(data))
			end
		end
	end

	local function saveOne(player: Player)
		local ds = store
		if not ds then
			return
		end
		local data: { [string]: number } = {}
		for name in defaults do
			data[name] = statValue(player, name).Value
		end
		local ok, err = pcall(function()
			ds:SetAsync("u" .. player.UserId, data)
		end)
		if not ok then
			warn("OrbitKit: could not save stats: " .. tostring(err))
		end
	end

	Players.PlayerAdded:Connect(setup)
	for _, p in Players:GetPlayers() do
		task.spawn(setup, p)
	end
	if store then
		Players.PlayerRemoving:Connect(saveOne)
		game:BindToClose(function()
			for _, p in Players:GetPlayers() do
				saveOne(p)
			end
		end)
	end
end

function Kit.getStat(player: Player, name: string): number
	return statValue(player, name).Value
end

function Kit.setStat(player: Player, name: string, value: number)
	statValue(player, name).Value = math.floor(value)
end

function Kit.addStat(player: Player, name: string, amount: number): number
	local v = statValue(player, name)
	v.Value += math.floor(amount)
	return v.Value
end

--------------------------------------------------------------------------------
-- Touch helpers
--------------------------------------------------------------------------------
-- Calls fn(player, character, humanoid) when a player touches the part.
-- Each player can only trigger it once every `cooldown` seconds (default 1).
function Kit.onTouch(part: BasePart, fn: (Player, Model, Humanoid) -> (), cooldown: number?)
	local wait = cooldown or 1
	local last: { [Player]: number } = {}
	part.Touched:Connect(function(hit: BasePart)
		local character = hit.Parent
		if not character or not character:IsA("Model") then
			return
		end
		local humanoid = character:FindFirstChildOfClass("Humanoid")
		local player = Players:GetPlayerFromCharacter(character)
		if not humanoid or not player or humanoid.Health <= 0 then
			return
		end
		local now = os.clock()
		if last[player] and now - last[player] < wait then
			return
		end
		last[player] = now
		fn(player, character, humanoid)
	end)
	Players.PlayerRemoving:Connect(function(p: Player)
		last[p] = nil
	end)
end

-- A spinning coin. Touch it to get `value` Coins. It comes back after `respawn` seconds.
function Kit.coin(position: Vector3, value: number?, respawn: number?, parent: Instance?): BasePart
	serverOnly("coin")
	local amount = value or 1
	local coin = Kit.part({
		name = "Coin",
		size = Vector3.new(0.6, 3, 3),
		cframe = CFrame.new(position),
		color = Color3.fromRGB(255, 200, 30),
		material = Enum.Material.Neon,
		shape = "Cylinder",
		canCollide = false,
		parent = parent,
	})
	local active = true
	Kit.spin(coin, 120)
	Kit.onTouch(coin, function(player)
		if not active then
			return
		end
		active = false
		Kit.addStat(player, "Coins", amount)
		coin.Transparency = 1
		task.delay(respawn or 10, function()
			coin.Transparency = 0
			active = true
		end)
	end, 0.2)
	return coin
end

-- Anything that touches this part dies (lava, spikes, ...).
function Kit.killBrick(part: BasePart)
	serverOnly("killBrick")
	part.Touched:Connect(function(hit: BasePart)
		local character = hit.Parent
		local humanoid = character and character:FindFirstChildOfClass("Humanoid")
		if humanoid then
			humanoid.Health = 0
		end
	end)
end

-- Obby checkpoint number `stage`. Stage 1 is where new players start.
-- Gives players a "Stage" stat and makes them respawn at their best checkpoint.
local checkpoints: { [number]: SpawnLocation } = {}
local checkpointHooked = false

function Kit.checkpoint(position: Vector3, stage: number, parent: Instance?): SpawnLocation
	serverOnly("checkpoint")
	local s = Instance.new("SpawnLocation")
	s.Name = "Checkpoint" .. stage
	s.Size = Vector3.new(8, 1, 8)
	s.Position = position + Vector3.new(0, 0.5, 0)
	s.Anchored = true
	s.Neutral = stage == 1
	s.AllowTeamChangeOnTouch = false
	s.Duration = 0
	s.Color = if stage == 1 then Color3.fromRGB(90, 200, 120) else Color3.fromRGB(80, 160, 255)
	s.Material = Enum.Material.SmoothPlastic
	s.TopSurface = Enum.SurfaceType.Smooth
	s.Parent = parent or workspace
	checkpoints[stage] = s
	statDefaults["Stage"] = statDefaults["Stage"] or 1

	Kit.onTouch(s, function(player)
		if Kit.getStat(player, "Stage") < stage then
			Kit.setStat(player, "Stage", stage)
			player.RespawnLocation = s
			Kit.notify(player, "Checkpoint " .. stage .. "!", 2)
		end
	end, 0.5)

	if not checkpointHooked then
		checkpointHooked = true
		local function hook(player: Player)
			local v = statValue(player, "Stage")
			if v.Value < 1 then
				v.Value = 1
			end
			local function apply()
				local cp = checkpoints[v.Value]
				if cp then
					player.RespawnLocation = cp
				end
			end
			v.Changed:Connect(apply)
			apply()
			player.CharacterAdded:Connect(apply)
		end
		Players.PlayerAdded:Connect(hook)
		for _, p in Players:GetPlayers() do
			task.spawn(hook, p)
		end
	end
	return s
end

-- A pad that teleports players to `destination`.
function Kit.teleportPad(position: Vector3, destination: Vector3, parent: Instance?): BasePart
	serverOnly("teleportPad")
	local pad = Kit.part({
		name = "TeleportPad",
		size = Vector3.new(6, 0.4, 6),
		position = position + Vector3.new(0, 0.2, 0),
		color = Color3.fromRGB(170, 90, 255),
		material = Enum.Material.Neon,
		parent = parent,
	})
	Kit.onTouch(pad, function(_player, character)
		character:PivotTo(CFrame.new(destination + Vector3.new(0, 4, 0)))
	end, 1.5)
	return pad
end

--------------------------------------------------------------------------------
-- Motion
--------------------------------------------------------------------------------
-- Moves an anchored part back and forth by `offset` over `seconds`, forever.
function Kit.mover(part: BasePart, offset: Vector3, seconds: number?): Tween
	local info = TweenInfo.new(seconds or 3, Enum.EasingStyle.Sine, Enum.EasingDirection.InOut, -1, true)
	local tween = TweenService:Create(part, info, { CFrame = part.CFrame + offset })
	tween:Play()
	return tween
end

-- Spins an anchored part around its up axis (degrees per second).
function Kit.spin(part: BasePart, degreesPerSecond: number?)
	local speed = math.rad(degreesPerSecond or 90)
	local conn: RBXScriptConnection
	conn = RunService.Heartbeat:Connect(function(dt: number)
		if not part.Parent then
			conn:Disconnect()
			return
		end
		part.CFrame = CFrame.new(part.Position) * CFrame.Angles(0, speed * dt, 0) * part.CFrame.Rotation
	end)
end

--------------------------------------------------------------------------------
-- On-screen messages (shown by OrbitKitClient)
--------------------------------------------------------------------------------
-- Big message at the top of the screen. player = nil sends it to everyone.
function Kit.notify(player: Player?, text: string, seconds: number?)
	serverOnly("notify")
	if player then
		remote:FireClient(player, "notify", text, seconds or 3)
	else
		remote:FireAllClients("notify", text, seconds or 3)
	end
end

-- A line in the top-left info list, e.g. Kit.hud(player, "Lap", "Lap 2/3"). text = "" removes it.
function Kit.hud(player: Player?, key: string, text: string)
	serverOnly("hud")
	if player then
		remote:FireClient(player, "hud", key, text)
	else
		remote:FireAllClients("hud", key, text)
	end
end

--------------------------------------------------------------------------------
-- Drivable car
--------------------------------------------------------------------------------
export type CarOptions = {
	name: string?,
	maxSpeed: number?, -- studs per second (default 70)
	parent: Instance?,
}

local WHEEL_R = 1.4

local function weld(a: BasePart, b: BasePart)
	local w = Instance.new("WeldConstraint")
	w.Part0 = a
	w.Part1 = b
	w.Parent = a
end

local function attach(part: BasePart, name: string, cf: CFrame): Attachment
	local a = Instance.new("Attachment")
	a.Name = name
	a.CFrame = cf
	a.Parent = part
	return a
end

-- Makes a car you can drive: walk up, sit in the driver's seat, then use
-- WASD / arrow keys (or the thumbstick on phones). Jump to get out.
-- cf is where the car stands on the ground, facing its LookVector. Example:
--   Kit.car(CFrame.new(0, 0, 20), Color3.fromRGB(220, 40, 40))
function Kit.car(cf: CFrame, color: Color3?, options: CarOptions?): Model
	serverOnly("car")
	local opts: CarOptions = options or {}
	local paint = color or Color3.fromRGB(220, 40, 40)
	local model = Kit.model(opts.name or "Car", opts.parent)
	local base = cf * CFrame.new(0, 0.3, 0) -- start a little above the ground

	local chassis = Kit.part({
		name = "Chassis",
		size = Vector3.new(6, 1.6, 11),
		cframe = base * CFrame.new(0, 1.7, 0),
		color = paint,
		material = Enum.Material.SmoothPlastic,
		anchored = false,
		parent = model,
	})
	chassis.CustomPhysicalProperties = PhysicalProperties.new(0.7, 0.3, 0, 1, 1)
	model.PrimaryPart = chassis

	local function body(name: string, size: Vector3, offset: Vector3, c: Color3, mat: Enum.Material, transparency: number?)
		local p = Kit.part({
			name = name,
			size = size,
			cframe = chassis.CFrame * CFrame.new(offset),
			color = c,
			material = mat,
			anchored = false,
			canCollide = false,
			transparency = transparency,
			parent = model,
		})
		p.Massless = true
		weld(chassis, p)
	end
	-- Open-top body so the driver stays visible.
	body("Hood", Vector3.new(5.8, 0.8, 3.6), Vector3.new(0, 1.2, -3.6), paint, Enum.Material.SmoothPlastic)
	body("Trunk", Vector3.new(5.8, 0.8, 2.4), Vector3.new(0, 1.2, 4.3), paint, Enum.Material.SmoothPlastic)
	body("Windshield", Vector3.new(5.4, 1.4, 0.2), Vector3.new(0, 1.9, -1.7), Color3.fromRGB(150, 210, 255), Enum.Material.Glass, 0.35)
	body("SeatBack", Vector3.new(2, 2, 0.4), Vector3.new(-1.2, 1.9, 2.1), Color3.fromRGB(40, 40, 45), Enum.Material.Fabric)
	body("HeadlightL", Vector3.new(1, 0.5, 0.2), Vector3.new(-2.2, 0.2, -5.55), Color3.fromRGB(255, 250, 220), Enum.Material.Neon)
	body("HeadlightR", Vector3.new(1, 0.5, 0.2), Vector3.new(2.2, 0.2, -5.55), Color3.fromRGB(255, 250, 220), Enum.Material.Neon)
	body("TaillightL", Vector3.new(1, 0.5, 0.2), Vector3.new(-2.2, 0.2, 5.55), Color3.fromRGB(255, 40, 40), Enum.Material.Neon)
	body("TaillightR", Vector3.new(1, 0.5, 0.2), Vector3.new(2.2, 0.2, 5.55), Color3.fromRGB(255, 40, 40), Enum.Material.Neon)

	local seat = Instance.new("VehicleSeat")
	seat.Name = "DriverSeat"
	seat.Size = Vector3.new(2, 0.4, 2)
	seat.CFrame = chassis.CFrame * CFrame.new(-1.2, 0.95, 1)
	seat.Color = Color3.fromRGB(40, 40, 45)
	seat.TopSurface = Enum.SurfaceType.Smooth
	seat.BottomSurface = Enum.SurfaceType.Smooth
	seat.HeadsUpDisplay = false
	seat.MaxSpeed = 0
	seat.Torque = 0
	seat.TurnSpeed = 0
	seat.Anchored = false
	seat.Massless = true
	seat.Parent = model
	weld(chassis, seat)

	local constraints = Kit.folder("Constraints", model)
	local maxSpeed = opts.maxSpeed or 70
	model:SetAttribute("OrbitCar", true)
	model:SetAttribute("MaxSpeed", maxSpeed)
	model:SetAttribute("WheelRadius", WHEEL_R)
	model:SetAttribute("MaxSteer", 32)
	model:SetAttribute("Torque", 2500)
	seat:SetAttribute("OrbitCar", true)

	-- Hinge attachments: the X axis is the turning axis. For wheels that is sideways,
	-- for steering it is pointed straight up.
	local UP = CFrame.Angles(0, 0, math.rad(90))
	local wheelGrip = PhysicalProperties.new(0.7, 1.5, 0, 100, 1)

	type WheelSpot = { tag: string, x: number, z: number, steers: boolean }
	local spots: { WheelSpot } = {
		{ tag = "FL", x = -3.7, z = -3.8, steers = true },
		{ tag = "FR", x = 3.7, z = -3.8, steers = true },
		{ tag = "RL", x = -3.7, z = 3.8, steers = false },
		{ tag = "RR", x = 3.7, z = 3.8, steers = false },
	}
	for _, w in spots do
		local tag, x, z, steers = w.tag, w.x, w.z, w.steers
		local centerInChassis = Vector3.new(x, WHEEL_R - 1.7, z)

		local wheel = Kit.part({
			name = "Wheel" .. tag,
			size = Vector3.new(1.2, WHEEL_R * 2, WHEEL_R * 2),
			cframe = chassis.CFrame * CFrame.new(centerInChassis),
			color = Color3.fromRGB(25, 25, 28),
			material = Enum.Material.SmoothPlastic,
			shape = "Cylinder",
			anchored = false,
			parent = model,
		})
		wheel.CustomPhysicalProperties = wheelGrip
		local noHit = Instance.new("NoCollisionConstraint")
		noHit.Part0 = chassis
		noHit.Part1 = wheel
		noHit.Parent = constraints

		local holder: BasePart = chassis
		local holderCf = CFrame.new(centerInChassis)
		if steers then
			local knuckle = Kit.part({
				name = "Knuckle" .. tag,
				size = Vector3.new(0.6, 0.6, 0.6),
				cframe = chassis.CFrame * CFrame.new(centerInChassis),
				transparency = 1,
				canCollide = false,
				anchored = false,
				parent = model,
			})
			knuckle.CustomPhysicalProperties = PhysicalProperties.new(2, 0.3, 0, 1, 1)
			local steer = Instance.new("HingeConstraint")
			steer.Name = "Steer" .. tag
			steer.Attachment0 = attach(chassis, "SteerA" .. tag, CFrame.new(centerInChassis) * UP)
			steer.Attachment1 = attach(knuckle, "SteerB" .. tag, UP)
			steer.ActuatorType = Enum.ActuatorType.Servo
			steer.ServoMaxTorque = 100000
			steer.AngularSpeed = 5
			steer.TargetAngle = 0
			steer.LimitsEnabled = true
			steer.LowerAngle = -40
			steer.UpperAngle = 40
			steer.Parent = constraints
			holder = knuckle
			holderCf = CFrame.new()
		end

		local drive = Instance.new("HingeConstraint")
		drive.Name = "Drive" .. tag
		drive.Attachment0 = attach(holder, "DriveA" .. tag, holderCf)
		drive.Attachment1 = attach(wheel, "DriveB" .. tag, CFrame.new())
		drive.ActuatorType = Enum.ActuatorType.Motor
		drive.MotorMaxTorque = 2500 -- also works as the parking brake
		drive.AngularVelocity = 0
		drive.Parent = constraints
	end

	-- Hand the car's physics to whoever is driving so it reacts instantly for them.
	seat:GetPropertyChangedSignal("Occupant"):Connect(function()
		local humanoid = seat.Occupant
		local character = humanoid and humanoid.Parent
		local player = if character and character:IsA("Model") then Players:GetPlayerFromCharacter(character) else nil
		for _, d in model:GetDescendants() do
			if d:IsA("BasePart") and not d.Anchored then
				pcall(function()
					if player then
						d:SetNetworkOwner(player)
					else
						d:SetNetworkOwnershipAuto()
					end
				end)
			end
		end
	end)
	return model
end

return Kit
