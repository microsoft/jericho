import os
import sys
import pytest
from os.path import join as pjoin

import jericho


DATA_PATH = os.path.abspath(pjoin(__file__, '..', "data"))


def test_multiple_instances():
    gamefile1 = pjoin(DATA_PATH, "905.z5")
    gamefile2 = pjoin(DATA_PATH, "tw-game.z8")

    # Make sure both frotz_lib have different handles.
    env1 = jericho.FrotzEnv(gamefile1, seed=-1)
    env2 = jericho.FrotzEnv(gamefile2)
    assert env1.frotz_lib._handle != env2.frotz_lib._handle

    # Test we can play two different games in parallel.
    state1, _ = env1.reset()
    state2, _ = env2.reset()
    assert "9:05 by Adam Cadre" in state1
    assert "TextWorld" in state2

    state1, _, _, _ = env1.step("examine me")
    env1.close()
    assert "You're covered with mud and dried sweat." in state1

    state2, _, _, _ = env2.step("examine me")
    env2.close()
    assert "As good-looking as ever." in state2


def test_load_restores_support_flag():
    env = jericho.FrotzEnv(pjoin(DATA_PATH, "905.z5"))
    walkthrough = env.get_walkthrough()
    assert env.is_fully_supported

    with pytest.warns(jericho.UnsupportedGameWarning):
        env.load(pjoin(DATA_PATH, "dummy.z8"))
    assert not env.is_fully_supported

    env.load(pjoin(DATA_PATH, "905.z5"))
    assert env.is_fully_supported
    assert env.get_walkthrough() == walkthrough


@pytest.mark.skipif(not os.path.exists(pjoin(DATA_PATH, "roms", "yomomma.z8")), reason="Missing data: roms/yomomma.z8")
def test_load_after_game_with_special_ram():
    # Loading 905.z5 after yomomma.z8 without shutting down the emulator first
    # used to free yomomma's special-RAM buffer twice and abort the process.
    env = jericho.FrotzEnv(pjoin(DATA_PATH, "roms", "yomomma.z8"), seed=-1)
    env.reset()
    env.load(pjoin(DATA_PATH, "905.z5"), seed=-1)
    obs, _, _, _ = env.step("look")
    assert "Bedroom" in obs
    env.close()


@pytest.mark.skipif(not os.path.exists(pjoin(DATA_PATH, "roms", "sherlock.z5")), reason="Missing data: roms/sherlock.z5")
def test_get_valid_actions_after_load():
    env = jericho.FrotzEnv(pjoin(DATA_PATH, "roms", "sherlock.z5"))
    env.reset(use_walkthrough_seed=True)
    assert len(env.get_valid_actions()) > 0  # Starts the worker pool for sherlock.z5.

    env.load(pjoin(DATA_PATH, "905.z5"))
    env.reset(use_walkthrough_seed=True)
    serial = env.get_valid_actions(use_parallel=False)
    assert "take wallet" in serial
    assert sorted(env.get_valid_actions()) == sorted(serial)


def test_for_memory_leaks():
    # Make sure we don't have severe memory leaks.

    def _get_mem():
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    unit = 1024  # Denominator to get memory usage in MB.
    if sys.platform == 'darwin':
        # According to https://github.com/apple/darwin-xnu/blob/master/bsd/man/man2/getrusage.2#L95
        # OSX outputs ru_maxrss in bytes rather then kilobytes.
        unit = 1024 * 1024

    gamefile1 = pjoin(DATA_PATH, "905.z5")
    env1 = jericho.FrotzEnv(gamefile1, seed=-1)
    env1.reset()
    del env1

    mem_start = _get_mem()
    print('Memory usage: {:.1f}MB'.format(mem_start / unit))
    for _ in range(1000):
        # Make sure we don't have memory leak.
        env1 = jericho.FrotzEnv(gamefile1, seed=-1)
        env1.reset()
        del env1

    mem_mid = _get_mem()
    print('Memory usage: {:.1f}MB ({:+.1f}MB)'.format(
           mem_mid / unit, (mem_mid-mem_start) / unit ))

    for _ in range(1000):
        env1 = jericho.FrotzEnv(gamefile1, seed=-1)
        env1.reset()
        del env1

    mem_end = _get_mem()
    print('Memory usage: {:.1f}MB ({:+.1f}MB)'.format(
          mem_end / unit, (mem_end-mem_mid) / unit))

    # Less than 1MB memory leak per 1000 load/unload cycles.
    assert (mem_mid - mem_start) < unit * unit
    assert (mem_end - mem_mid) < unit * unit


def test_copy():
    rom = pjoin(DATA_PATH, "905.z5")
    env = jericho.FrotzEnv(rom)
    env.reset(use_walkthrough_seed=True)

    walkthrough = env.get_walkthrough()
    expected = [env.step(act) for act in walkthrough]

    env.reset(use_walkthrough_seed=True)
    for i, act in enumerate(walkthrough):
        obs, rew, done, info = env.step(act)

        if i + 1 < len(walkthrough):
            fork = env.copy()
            for j, cmd in enumerate(walkthrough[i+1:], start=i+1):
                obs, rew, done, info = fork.step(cmd)
                assert (obs, rew, done, info) == expected[j]


@pytest.mark.skipif(not os.path.exists(pjoin(DATA_PATH, "roms", "yomomma.z8")), reason="Missing data: roms/yomomma.z8")
def test_saving_opcode_in_state():
    # At some point in yomomma.z8, the player is asked to hit [enter] to continue.
    # Restoring to that particular state without setting the opcode appropriately
    # would result in the emulator halting.
    COMMANDS = [
        'south', 'southeast', 'sit', 'wait', 'yes', 'west', 'north',  # Actions needed to reach the corner case.
        'get in stage',  # -> opcode == 246 (z_read_char)
        '',  # Pressing [enter] -> opcode == 246 (z_read_char)
        '[save]',
        '',  # Pressing [enter] -> opcode == 228 (z_read_line)
        '[restore]',  # If not resetted properly, opcode == 228 (z_read_line) instaead of 246 (z_read_char)
        'examine something',  # Causes an illegal opcode
        'look'  # Emulator has halted.
    ]

    rom = pjoin(DATA_PATH, "roms", "yomomma.z8")
    env = jericho.FrotzEnv(rom, seed=-1)
    env.reset()

    state = None
    for cmd in COMMANDS:
        if cmd == "[save]":
            state = env.get_state()
        elif cmd == "[restore]":
            env.set_state(state)
        else:
            obs, rew, done, info = env.step(cmd)
            assert not env._emulator_halted()


@pytest.mark.skipif(not os.path.exists(pjoin(DATA_PATH, "roms", "sherlock.z5")), reason="Missing data: roms/sherlock.z5")
def test_undo_without_saved_state():
    # Undo is disabled (MAX_UNDO_SLOTS == 0), so there is never an undo state.
    # sherlock.z5 calls @restore_undo regardless, which used to segfault (issue #92).
    rom = pjoin(DATA_PATH, "roms", "sherlock.z5")
    env = jericho.FrotzEnv(rom, seed=-1)
    env.reset()
    env.step("look")
    obs, _, _, _ = env.step("undo")
    assert "UNDO is not available" in obs
    assert not env._emulator_halted()
    env.step("look")


def test_very_long_action():
    rom = pjoin(DATA_PATH, "905.z5")
    env = jericho.FrotzEnv(rom, seed=-1)
    env.reset()

    long_command = "It's a " + "very " * 36 + "long action!"
    assert len(long_command) == 199
    env.step(long_command)
    env.step(long_command * 2)

    long_command = "It's a " + "très " * 36 + "long action!"
    assert len(long_command) == 199
    env.step(long_command)
    env.step(long_command * 2)


# sherlock.z5 keeps its dictionary above the part of the story file that ztools
# holds in one buffer, so get_dictionary() reads it through the ztools page cache.
@pytest.mark.skipif(not os.path.exists(pjoin(DATA_PATH, "roms", "sherlock.z5")), reason="Missing data: roms/sherlock.z5")
def test_get_dictionary_repeated():
    rom = pjoin(DATA_PATH, "roms", "sherlock.z5")
    env = jericho.FrotzEnv(rom)
    words = [w.word for w in env.get_dictionary()]
    assert len(words) == 1193
    for _ in range(3):
        assert [w.word for w in env.get_dictionary()] == words


@pytest.mark.skipif(not os.path.exists(pjoin(DATA_PATH, "roms", "sherlock.z5")), reason="Missing data: roms/sherlock.z5")
def test_get_valid_actions_repeated():
    rom = pjoin(DATA_PATH, "roms", "sherlock.z5")
    env = jericho.FrotzEnv(rom)
    env.reset(use_walkthrough_seed=True)
    first = env.get_valid_actions(use_parallel=False)
    assert len(first) > 0
    second = env.get_valid_actions(use_parallel=False)
    assert len(second) == len(first)


# Actions leading inside the zipper in spellbrkr.z3. From there, "turn off zipper"
# makes the game move the zipper into the player while the player is still inside
# the zipper. With a plain @insert_obj the two objects become each other's parent
# and the game loops forever looking for the room that contains the player.
SPELLBREAKER_ENTER_ZIPPER = [
    'z', 'z', 'z', 'z', 's', 'take bread', 's', 'learn lesoch', 'cast lesoch',
    'take cube', 'write 1 on cube', 'learn blorple', 'blorple 1', 'frotz burin',
    'd', 'd', 'z', 'z', 'z', 'z', 'z', 'z', 'get stained scroll',
    'read stained scroll', 'gnusto caskly', 'learn blorple', 'blorple 1', 'e', 's',
    'take zipper', 'open zipper', 'reach in zipper', 'look in zipper', 'enter zipper',
]


@pytest.mark.skipif(not os.path.exists(pjoin(DATA_PATH, "roms", "spellbrkr.z3")), reason="Missing data: roms/spellbrkr.z3")
def test_max_opcodes_per_step():
    rom = pjoin(DATA_PATH, "roms", "spellbrkr.z3")
    env = jericho.FrotzEnv(rom, seed=0)
    env.reset()
    for cmd in SPELLBREAKER_ENTER_ZIPPER:
        env.step(cmd)

    state = env.get_state()
    env.set_max_opcodes_per_step(1000000)
    assert env.get_max_opcodes_per_step() == 1000000

    # The game never asks for input again: the step is cut short.
    env.step("turn off zipper")
    assert env._emulator_halted()
    obs, _, _, _ = env.step("look")
    assert obs == "Emulator halted due to runtime error.\n"

    # A reset clears the halted flag, after which an earlier state can be restored.
    env.reset()
    env.set_state(state)
    obs, _, _, _ = env.step("look")
    assert not env._emulator_halted()
    assert "in the zipper" in obs
