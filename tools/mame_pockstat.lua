-- Macondo: MAME PocketStation autoboot script.
-- Environment:
--   MACO_SNAP_FRAMES  frame after which the final snapshot is taken (default 600)
--   MACO_SNAPS        comma separated extra snapshot frames, e.g. "300,600"
--   MACO_PRESS        "Action Button:200-210;Right:300-340" (field name:first-last frame)
--   MACO_PEEK         comma separated hex addresses read as 32-bit words at the end
--   MACO_LOG          file that receives the "peek ADDR VALUE" lines
--   MACO_OUT          snapshot directory (snapshots are renamed fNNNN.png)
local frames = tonumber(os.getenv("MACO_SNAP_FRAMES") or "600")
local out = os.getenv("MACO_OUT")
local extra = {}
for n in string.gmatch(os.getenv("MACO_SNAPS") or "", "%d+") do extra[tonumber(n)] = true end
local presses = {}
for field, a, b in string.gmatch(os.getenv("MACO_PRESS") or "", "([%a ]+):(%d+)-(%d+)") do
  presses[#presses + 1] = {field = field, first = tonumber(a), last = tonumber(b)}
end
local peeks = {}
for a in string.gmatch(os.getenv("MACO_PEEK") or "", "%x+") do peeks[#peeks + 1] = tonumber(a, 16) end
local log = os.getenv("MACO_LOG")
local count = 0
local function snap(n)
  manager.machine.video:snapshot()
  if out then os.rename(out .. "/pockstat/0000.png", string.format("%s/pockstat/f%05d.png", out, n)) end
end
local function write_log()
  if not log or #peeks == 0 then return end
  local space = manager.machine.devices[":maincpu"].spaces["program"]
  local f = io.open(log, "w")
  for _, a in ipairs(peeks) do
    f:write(string.format("peek %x %d\n", a, space:read_u32(a)))
  end
  f:close()
end
local function on_frame()
  count = count + 1
  local port = manager.machine.ioport.ports[":BUTTONS"]
  if port then
    for _, p in ipairs(presses) do
      local field = port.fields[p.field]
      if field then field:set_value((count >= p.first and count < p.last) and 1 or 0) end
    end
  end
  if extra[count] then snap(count) end
  if count == frames then
    snap(count)
    write_log()
  elseif count == frames + 2 then
    manager.machine:exit()
  end
end
if emu.register_frame_done then
  emu.register_frame_done(on_frame, "frame")
else
  emu.add_machine_frame_notifier(on_frame)
end
