using UnityEngine;
#if ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif

namespace Playtester
{
    /// <summary>Maps the keyboard to the same 8 discrete actions the agent uses.</summary>
    public static class KeyboardInput
    {
        public static int Current()
        {
            bool left, right, jump, interact, pause;
#if ENABLE_INPUT_SYSTEM
            var k = Keyboard.current;
            if (k == null) return PlayerController2D.Noop;
            left = k.aKey.isPressed || k.leftArrowKey.isPressed;
            right = k.dKey.isPressed || k.rightArrowKey.isPressed;
            jump = k.spaceKey.isPressed || k.wKey.isPressed || k.upArrowKey.isPressed;
            interact = k.eKey.wasPressedThisFrame;
            pause = k.escapeKey.wasPressedThisFrame || k.pKey.wasPressedThisFrame;
#else
            left = Input.GetKey(KeyCode.A) || Input.GetKey(KeyCode.LeftArrow);
            right = Input.GetKey(KeyCode.D) || Input.GetKey(KeyCode.RightArrow);
            jump = Input.GetKey(KeyCode.Space) || Input.GetKey(KeyCode.W) || Input.GetKey(KeyCode.UpArrow);
            interact = Input.GetKeyDown(KeyCode.E);
            pause = Input.GetKeyDown(KeyCode.Escape) || Input.GetKeyDown(KeyCode.P);
#endif
            if (pause) return PlayerController2D.Pause;
            if (interact) return PlayerController2D.Interact;
            if (left && jump) return PlayerController2D.LeftJump;
            if (right && jump) return PlayerController2D.RightJump;
            if (jump) return PlayerController2D.Jump;
            if (left) return PlayerController2D.Left;
            if (right) return PlayerController2D.Right;
            return PlayerController2D.Noop;
        }
    }
}
