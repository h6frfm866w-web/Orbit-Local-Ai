--!strict
-- OrbitKitServer: loads OrbitKit on the server so its on-screen messages work, and (only while you
-- test in Roblox Studio) shows script errors on screen so you can paste them into Nyvorra to get them fixed.
-- Lives in ServerScriptService. Nothing to change here.
local RunService = game:GetService("RunService")
local ScriptContext = game:GetService("ScriptContext")
local ReplicatedStorage = game:GetService("ReplicatedStorage")

require(ReplicatedStorage:WaitForChild("OrbitKit"))

if RunService:IsStudio() then
	local remote = ReplicatedStorage:WaitForChild("OrbitKitRemote") :: RemoteEvent
	local seen: { [string]: boolean } = {}
	ScriptContext.Error:Connect(function(message: string, trace: string, source: Instance?)
		local where = if source then source:GetFullName() else "a script"
		local line = string.match(trace, ":(%d+)") or "?"
		local text = string.format("%s, line %s: %s", where, line, message)
		if not seen[text] then
			seen[text] = true
			remote:FireAllClients("error", text)
		end
	end)
end
