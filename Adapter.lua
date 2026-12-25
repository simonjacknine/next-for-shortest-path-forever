local _, NS = ...
local Adapter = {}
NS.Adapter = Adapter

local OWNER = "QuestTargets"
local active, callingHost

local function readable(value)
    return type(issecretvalue) ~= "function" or not issecretvalue(value)
end

local function plain(value)
    return readable(value) and type(value) == "table" and getmetatable(value) == nil
end

-- Probes run while rendering the picker. Inspect only the published API.
local function resolve()
    if type(GetBuildInfo) ~= "function" then return end
    local ok, _, _, _, interface = pcall(GetBuildInfo)
    if not ok or not readable(interface) or interface ~= 16001 then return end
    local host = _G.ShortestPathForever
    if not readable(host) or type(host) ~= "table" then return end
    local api = rawget(host, "API")
    if not readable(api) or type(api) ~= "table" then return end
    local version = rawget(api, "version")
    local read, send = rawget(api, "JourneyState"), rawget(api, "Navigate")
    if readable(version) and version == 2 and readable(read) and type(read) == "function"
        and readable(send) and type(send) == "function" then
        return api, read, send
    end
end

function Adapter.IsAvailable(probe)
    return resolve() ~= nil
end

local function current(ctx)
    if not plain(ctx) or not readable(ctx.IsCurrent) or type(ctx.IsCurrent) ~= "function" then return false end
    local ok, live = pcall(ctx.IsCurrent)
    return ok and readable(live) and live == true
end

function Adapter.OnEnable(ctx)
    if not current(ctx) or not Adapter.IsAvailable(ctx) then return false end
    active = ctx
    return true
end

function Adapter.OnDisable()
    active = nil
end

local function blocked(ctx)
    if callingHost then return "busy" end
    if not readable(ctx) or not rawequal(active, ctx) or not current(ctx)
        or type(InCombatLockdown) ~= "function" then
        return "failed"
    end
    local ok, combat = pcall(InCombatLockdown)
    if not ok or not readable(combat) then return "failed" end
    if combat then return "busy" end
end

-- Synchronous host callbacks must not turn a single click into another send.
local function callHost(fn, ...)
    callingHost = true
    local ok, value = pcall(fn, ...)
    callingHost = false
    return ok, value
end

local function journeyProblem(state)
    if not plain(state) then return "failed" end
    local busy, owner, block = state.busy, state.owner, state.blocked
    local pending, settling = state.pending, state.settling
    if not readable(busy) or type(busy) ~= "boolean"
        or not readable(owner) or (owner ~= nil and type(owner) ~= "string")
        or not readable(block)
        or not readable(pending) or (pending ~= nil and type(pending) ~= "boolean")
        or not readable(settling) or (settling ~= nil and type(settling) ~= "boolean") then
        return "failed"
    end
    -- A paused route can still have an owner. Player guidance has none.
    if block or pending or settling or (owner ~= OWNER and (busy or owner ~= nil)) then
        return "busy"
    end
end

-- A state read authorizes only this call and only the API that answered it.
local function destinationHandler(ctx)
    local reason = blocked(ctx)
    if reason then return nil, reason end
    local api, read, send = resolve()
    if not api then return nil, "failed" end
    local ok, state = callHost(read)
    if not ok then return nil, "failed" end
    reason = journeyProblem(state) or blocked(ctx)
    if reason then return nil, reason end
    local latest, reader, sender = resolve()
    if not rawequal(api, latest) or read ~= reader or send ~= sender then return nil, "failed" end
    return send
end

function Adapter.Check(ctx)
    local send, reason = destinationHandler(ctx)
    if not send then return false, reason end
    return true
end

local fields = {mapID=true, x=true, y=true, targetName=true}

local function fraction(value)
    return type(value) == "number" and value >= 0 and value <= 1
end

-- Accept only the already-clean, four-field SourceContract.Navigation shape.
local function valid(request)
    if not plain(request) then return false end
    for key, value in next, request do
        if not readable(key) or type(key) ~= "string" or not fields[key] or not readable(value) then
            return false
        end
    end
    local id, name = request.mapID, request.targetName
    return type(id) == "number" and id >= 1 and id <= 2147483647 and id % 1 == 0
        and fraction(request.x) and fraction(request.y)
        and type(name) == "string" and #name > 0 and #name <= 180
        and not name:find("^%s") and not name:find("%s$") and not name:find("[%c%[%];/|]")
end

function Adapter.Navigate(ctx, request)
    if not valid(request) then return false, "failed" end
    local map, x, y, name = request.mapID, request.x, request.y, request.targetName
    local send, reason = destinationHandler(ctx)
    if not send then return false, reason end
    local ok, accepted = callHost(send, OWNER, map, x, y, name, "objective")
    if ok and readable(accepted) and accepted == true then return true end
    return false, "failed"
end
