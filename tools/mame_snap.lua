-- Macondo: MAME autoboot script. Runs N frames, optionally holds an input,
-- saves one snapshot and exits.  Environment: MACO_SNAP_FRAMES (default 600).
local frames = tonumber(os.getenv("MACO_SNAP_FRAMES") or "600")
local count = 0
local function on_frame()
  count = count + 1
  if count == frames then
    manager.machine.video:snapshot()
  elseif count == frames + 2 then
    manager.machine:exit()
  end
end
if emu.register_frame_done then
  emu.register_frame_done(on_frame, "frame")
else
  emu.add_machine_frame_notifier(on_frame)
end
