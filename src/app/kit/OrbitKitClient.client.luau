--!strict
-- OrbitKitClient: shows OrbitKit messages and drives OrbitKit cars for this player.
-- Lives in StarterPlayer > StarterPlayerScripts.

local Players = game:GetService("Players")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")

local player = Players.LocalPlayer
local playerGui = player:WaitForChild("PlayerGui") :: PlayerGui

--------------------------------------------------------------------------------
-- Screen: message banner + info list
--------------------------------------------------------------------------------
local gui = Instance.new("ScreenGui")
gui.Name = "OrbitKitGui"
gui.ResetOnSpawn = false
gui.IgnoreGuiInset = false
gui.DisplayOrder = 10
gui.Parent = playerGui

local banner = Instance.new("TextLabel")
banner.Name = "Banner"
banner.AnchorPoint = Vector2.new(0.5, 0)
banner.Position = UDim2.new(0.5, 0, 0, 16)
banner.Size = UDim2.new(0, 0, 0, 48)
banner.AutomaticSize = Enum.AutomaticSize.X
banner.BackgroundColor3 = Color3.fromRGB(15, 15, 20)
banner.BackgroundTransparency = 1
banner.TextColor3 = Color3.fromRGB(255, 255, 255)
banner.TextTransparency = 1
banner.Font = Enum.Font.GothamBold
banner.TextSize = 24
banner.Text = ""
banner.Parent = gui
local bannerPad = Instance.new("UIPadding")
bannerPad.PaddingLeft = UDim.new(0, 22)
bannerPad.PaddingRight = UDim.new(0, 22)
bannerPad.Parent = banner
local bannerCorner = Instance.new("UICorner")
bannerCorner.CornerRadius = UDim.new(0, 14)
bannerCorner.Parent = banner

local info = Instance.new("Frame")
info.Name = "Info"
info.Position = UDim2.new(0, 16, 0, 16)
info.Size = UDim2.new(0, 260, 0, 0)
info.AutomaticSize = Enum.AutomaticSize.Y
info.BackgroundTransparency = 1
info.Parent = gui
local infoList = Instance.new("UIListLayout")
infoList.Padding = UDim.new(0, 6)
infoList.SortOrder = Enum.SortOrder.Name
infoList.Parent = info

local showToken = 0
local function showBanner(text: string, seconds: number)
	showToken += 1
	local mine = showToken
	banner.Text = text
	local fadeIn = TweenInfo.new(0.2)
	TweenService:Create(banner, fadeIn, { BackgroundTransparency = 0.2, TextTransparency = 0 }):Play()
	task.delay(seconds, function()
		if mine == showToken then
			TweenService:Create(banner, TweenInfo.new(0.4), { BackgroundTransparency = 1, TextTransparency = 1 }):Play()
		end
	end)
end

local function setInfo(key: string, text: string)
	local existing = info:FindFirstChild(key)
	if text == "" then
		if existing then
			existing:Destroy()
		end
		return
	end
	local label: TextLabel
	if existing and existing:IsA("TextLabel") then
		label = existing
	else
		label = Instance.new("TextLabel")
		label.Name = key
		label.Size = UDim2.new(0, 0, 0, 34)
		label.AutomaticSize = Enum.AutomaticSize.X
		label.BackgroundColor3 = Color3.fromRGB(15, 15, 20)
		label.BackgroundTransparency = 0.25
		label.TextColor3 = Color3.fromRGB(255, 255, 255)
		label.Font = Enum.Font.GothamMedium
		label.TextSize = 18
		local pad = Instance.new("UIPadding")
		pad.PaddingLeft = UDim.new(0, 12)
		pad.PaddingRight = UDim.new(0, 12)
		pad.Parent = label
		local corner = Instance.new("UICorner")
		corner.CornerRadius = UDim.new(0, 10)
		corner.Parent = label
		label.Parent = info
	end
	label.Text = text
end

--------------------------------------------------------------------------------
-- Errors while testing in Studio: listed on screen, ready to copy into Nyvorra
--------------------------------------------------------------------------------
local errorLines: { string } = {}
local errorBox: TextBox? = nil

local function showError(text: string)
	if not RunService:IsStudio() or table.find(errorLines, text) or #errorLines >= 12 then
		return
	end
	table.insert(errorLines, text)
	if not errorBox then
		local panel = Instance.new("Frame")
		panel.Name = "OrbitErrors"
		panel.AnchorPoint = Vector2.new(0.5, 1)
		panel.Position = UDim2.new(0.5, 0, 1, -16)
		panel.Size = UDim2.new(0.9, 0, 0, 190)
		panel.BackgroundColor3 = Color3.fromRGB(40, 12, 12)
		panel.BackgroundTransparency = 0.08
		panel.Parent = gui
		local corner = Instance.new("UICorner")
		corner.CornerRadius = UDim.new(0, 12)
		corner.Parent = panel
		local title = Instance.new("TextLabel")
		title.BackgroundTransparency = 1
		title.Position = UDim2.new(0, 14, 0, 8)
		title.Size = UDim2.new(1, -60, 0, 24)
		title.Font = Enum.Font.GothamBold
		title.TextSize = 17
		title.TextXAlignment = Enum.TextXAlignment.Left
		title.TextColor3 = Color3.fromRGB(255, 200, 200)
		title.Text = "Script errors. Click the text, press Ctrl+A (Cmd+A on Mac), copy it into Nyvorra and ask it to fix them."
		title.TextScaled = true
		title.Parent = panel
		local close = Instance.new("TextButton")
		close.AnchorPoint = Vector2.new(1, 0)
		close.Position = UDim2.new(1, -8, 0, 6)
		close.Size = UDim2.new(0, 34, 0, 28)
		close.Text = "X"
		close.Font = Enum.Font.GothamBold
		close.TextSize = 16
		close.TextColor3 = Color3.fromRGB(255, 255, 255)
		close.BackgroundColor3 = Color3.fromRGB(90, 30, 30)
		close.Parent = panel
		close.Activated:Connect(function()
			panel.Visible = false
		end)
		local box = Instance.new("TextBox")
		box.Position = UDim2.new(0, 12, 0, 40)
		box.Size = UDim2.new(1, -24, 1, -52)
		box.BackgroundColor3 = Color3.fromRGB(20, 6, 6)
		box.TextColor3 = Color3.fromRGB(255, 235, 235)
		box.Font = Enum.Font.Code
		box.TextSize = 14
		box.TextXAlignment = Enum.TextXAlignment.Left
		box.TextYAlignment = Enum.TextYAlignment.Top
		box.TextWrapped = true
		box.MultiLine = true
		box.ClearTextOnFocus = false
		box.TextEditable = false
		box.Parent = panel
		errorBox = box
	end
	local box = errorBox
	if box then
		box.Text = "Roblox Studio errors:\n" .. table.concat(errorLines, "\n")
		local panel = box.Parent
		if panel and panel:IsA("Frame") then
			panel.Visible = true
		end
	end
end

if RunService:IsStudio() then
	local ScriptContext = game:GetService("ScriptContext")
	ScriptContext.Error:Connect(function(message: string, trace: string, source: Instance?)
		local where = if source then source:GetFullName() else "a script"
		local line = string.match(trace, ":(%d+)") or "?"
		showError(string.format("%s, line %s: %s", where, line, message))
	end)
end

task.spawn(function()
	local remote = ReplicatedStorage:WaitForChild("OrbitKitRemote") :: RemoteEvent
	remote.OnClientEvent:Connect(function(kind: string, a: any, b: any)
		if kind == "notify" then
			showBanner(tostring(a), tonumber(b) or 3)
		elseif kind == "hud" then
			setInfo(tostring(a), tostring(b or ""))
		elseif kind == "error" then
			showError(tostring(a))
		end
	end)
end)

--------------------------------------------------------------------------------
-- Driving OrbitKit cars
--------------------------------------------------------------------------------
local driveConn: RBXScriptConnection? = nil

local function stopDriving()
	if driveConn then
		driveConn:Disconnect()
		driveConn = nil
	end
	setInfo("~Speed", "")
end

local function startDriving(seat: VehicleSeat)
	stopDriving()
	local car = seat:FindFirstAncestorOfClass("Model")
	if not car or not car:GetAttribute("OrbitCar") then
		return
	end
	local chassis = car.PrimaryPart
	if not chassis then
		return
	end
	local drives: { HingeConstraint } = {}
	local steers: { HingeConstraint } = {}
	for _, d in car:GetDescendants() do
		if d:IsA("HingeConstraint") then
			if string.sub(d.Name, 1, 5) == "Drive" then
				table.insert(drives, d)
			elseif string.sub(d.Name, 1, 5) == "Steer" then
				table.insert(steers, d)
			end
		end
	end

	local maxSpeed = (car:GetAttribute("MaxSpeed") :: number?) or 70
	local radius = (car:GetAttribute("WheelRadius") :: number?) or 1.4
	local maxSteer = (car:GetAttribute("MaxSteer") :: number?) or 32
	local torque = (car:GetAttribute("Torque") :: number?) or 2500

	-- If the car goes the wrong way (or steers the wrong way) these flip once to fix it.
	local driveSign = (car:GetAttribute("DriveSign") :: number?) or -1
	local steerSign = (car:GetAttribute("SteerSign") :: number?) or -1
	local wrongDrive, wrongSteer = 0, 0
	local upsideDown = 0
	local lastSpeed = 0

	driveConn = RunService.Heartbeat:Connect(function(dt: number)
		if seat.Occupant == nil or not chassis.Parent then
			stopDriving()
			return
		end
		local throttle = seat.ThrottleFloat
		local steer = seat.SteerFloat
		local look = chassis.CFrame.LookVector
		local forwardSpeed = chassis.AssemblyLinearVelocity:Dot(look)

		for _, h in drives do
			if throttle ~= 0 then
				h.MotorMaxTorque = torque
				h.AngularVelocity = driveSign * throttle * maxSpeed / radius
			else
				h.MotorMaxTorque = torque * 0.12 -- coast, slowly rolling to a stop
				h.AngularVelocity = 0
			end
		end
		local steerScale = 1 - math.clamp(math.abs(forwardSpeed) / (maxSpeed * 1.6), 0, 0.5)
		for _, h in steers do
			h.TargetAngle = steerSign * steer * maxSteer * steerScale
		end

		-- Self-correct the motor direction: pressing forward should speed the car up forward.
		-- (Only counts when the car is speeding up the wrong way, so braking never trips it.)
		local accel = (forwardSpeed - lastSpeed) / math.max(dt, 1 / 240)
		lastSpeed = forwardSpeed
		if math.abs(throttle) > 0.5 and math.abs(forwardSpeed) > 4 and math.abs(accel) > 3 then
			if math.sign(forwardSpeed) ~= math.sign(throttle) and math.sign(accel) ~= math.sign(throttle) then
				wrongDrive += dt
				if wrongDrive > 0.6 then
					driveSign = -driveSign
					car:SetAttribute("DriveSign", driveSign)
					wrongDrive = 0
				end
			else
				wrongDrive = 0
			end
		end
		-- Self-correct steering: steering right (+) while going forward turns clockwise (yaw < 0).
		local yaw = chassis.AssemblyAngularVelocity.Y
		if math.abs(steer) > 0.5 and forwardSpeed > 10 and math.abs(yaw) > 0.3 then
			local expected = -math.sign(steer)
			if math.sign(yaw) ~= expected then
				wrongSteer += dt
				if wrongSteer > 0.8 then
					steerSign = -steerSign
					car:SetAttribute("SteerSign", steerSign)
					wrongSteer = 0
				end
			else
				wrongSteer = 0
			end
		end

		-- Flipped over? Put it back on its wheels after 2 seconds.
		if chassis.CFrame.UpVector.Y < 0.3 then
			upsideDown += dt
			if upsideDown > 2 then
				upsideDown = 0
				local pos = chassis.Position + Vector3.new(0, 4, 0)
				local flat = Vector3.new(look.X, 0, look.Z)
				if flat.Magnitude < 0.1 then
					flat = Vector3.new(0, 0, -1)
				end
				car:PivotTo(CFrame.lookAt(pos, pos + flat.Unit))
				chassis.AssemblyLinearVelocity = Vector3.zero
				chassis.AssemblyAngularVelocity = Vector3.zero
			end
		else
			upsideDown = 0
		end

		setInfo("~Speed", string.format("%d mph", math.floor(math.abs(forwardSpeed) * 0.6)))
	end)
end

local function watchCharacter(character: Model)
	local humanoid = character:WaitForChild("Humanoid") :: Humanoid
	humanoid.Seated:Connect(function(active: boolean, seatPart: BasePart?)
		if active and seatPart and seatPart:IsA("VehicleSeat") and seatPart:GetAttribute("OrbitCar") then
			startDriving(seatPart)
		else
			stopDriving()
		end
	end)
	humanoid.Died:Connect(stopDriving)
end

if player.Character then
	task.spawn(watchCharacter, player.Character)
end
player.CharacterAdded:Connect(watchCharacter)
