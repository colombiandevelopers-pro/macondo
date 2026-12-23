-- Macondo: MAME Sega VMU (svmu) autoboot script.
-- Environment:
--   MACO_SNAP_FRAMES  frame after which the final snapshot is taken (default 600)
--   MACO_SNAPS        comma separated extra snapshot frames, e.g. "300,600"
--   MACO_PRESS        "Button A:200-210;Right:300-340" (P3 field name:first-last frame)
--   MACO_PEEK         comma separated hex RAM (data space) addresses read as bytes
--   MACO_PEEK_AT      comma separated frames at which the peeks are logged (and the final frame)
--   MACO_LOG          file that receives "snap FRAME" and "peek FRAME ADDR VALUE" lines
-- Snapshots are written by MAME in order (svmu/0000.png, 0001.png, ...); the
-- log lists the frame of each one.
local frames = tonumber(os.getenv("MACO_SNAP_FRAMES") or "600")
local extra = {}
for n in string.gmatch(os.getenv("MACO_SNAPS") or "", "%d+") do extra[tonumber(n)] = true end
local presses = {}
for field, a, b in string.gmatch(os.getenv("MACO_PRESS") or "", "([%a ]+):(%d+)-(%d+)") do
  presses[#presses + 1] = {field = field, first = tonumber(a), last = tonumber(b)}
end
local peeks = {}
for a in string.gmatch(os.getenv("MACO_PEEK") or "", "%x+") do peeks[#peeks + 1] = tonumber(a, 16) end
local peek_at = {}
for n in string.gmatch(os.getenv("MACO_PEEK_AT") or "", "%d+") do peek_at[tonumber(n)] = true end
peek_at[frames] = true
local logf = io.open(os.getenv("MACO_LOG") or "mame_vmu.log", "w")
local count = 0
local function log(text)
  logf:write(text .. "\n")
  logf:flush()
end
local function write_peeks(n)
  local ok, err = pcall(function()
    local space = manager.machine.devices[":maincpu"].spaces["data"]
    for _, a in ipairs(peeks) do
      log(string.format("peek %d %x %d", n, a, space:read_u8(a)))
    end
  end)
  if not ok then log("error " .. tostring(err)) end
end
local function on_frame()
  count = count + 1
  local port = manager.machine.ioport.ports[":P3"]
  if port then
    local held = {}
    for _, p in ipairs(presses) do
      if held[p.field] == nil then held[p.field] = 0 end
      if count >= p.first and count < p.last then held[p.field] = 1 end
    end
    for name, value in pairs(held) do
      local field = port.fields[name]
      if field then field:set_value(value) end
    end
  end
  if extra[count] or count == frames then
    manager.machine.video:snapshot()
    log("snap " .. count)
  end
  if peek_at[count] then write_peeks(count) end
  if count == frames + 2 then
    log("exit " .. count)
    logf:close()
    manager.machine:exit()
  end
end
log("start")
if emu.register_frame_done then
  emu.register_frame_done(on_frame, "frame")
else
  emu.add_machine_frame_notifier(on_frame)
end
