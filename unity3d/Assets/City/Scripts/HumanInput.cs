using UnityEngine;
#if ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif

namespace GlitchCity
{
    /// <summary>Keyboard and mouse for a human player (the agent drives through actions instead).
    /// WASD move, mouse or arrow keys turn, Shift sprint, Space jump, E interact, P or Esc pause.</summary>
    public static class HumanInput
    {
#if ENABLE_INPUT_SYSTEM
        static bool Held(Key k) => Keyboard.current != null && Keyboard.current[k].isPressed;
        static bool Pressed(Key k) => Keyboard.current != null && Keyboard.current[k].wasPressedThisFrame;
        public static Vector2 Move() => new Vector2((Held(Key.D) ? 1 : 0) - (Held(Key.A) ? 1 : 0), (Held(Key.W) ? 1 : 0) - (Held(Key.S) ? 1 : 0));
        public static float TurnDegrees(float dt) =>
            (Mouse.current != null && Cursor.lockState == CursorLockMode.Locked ? Mouse.current.delta.ReadValue().x * 0.15f : 0f)
            + ((Held(Key.RightArrow) ? 1 : 0) - (Held(Key.LeftArrow) ? 1 : 0)) * 120f * dt;
        public static bool Sprint => Held(Key.LeftShift) || Held(Key.RightShift);
        public static bool Jump => Held(Key.Space);
        public static bool Interact => Pressed(Key.E);
        public static bool Pause => Pressed(Key.P) || Pressed(Key.Escape);
        public static bool Click => Mouse.current != null && Mouse.current.leftButton.wasPressedThisFrame;
#else
        public static Vector2 Move() => new Vector2((Input.GetKey(KeyCode.D) ? 1 : 0) - (Input.GetKey(KeyCode.A) ? 1 : 0), (Input.GetKey(KeyCode.W) ? 1 : 0) - (Input.GetKey(KeyCode.S) ? 1 : 0));
        public static float TurnDegrees(float dt) =>
            (Cursor.lockState == CursorLockMode.Locked ? Input.GetAxisRaw("Mouse X") * 2f : 0f)
            + ((Input.GetKey(KeyCode.RightArrow) ? 1 : 0) - (Input.GetKey(KeyCode.LeftArrow) ? 1 : 0)) * 120f * dt;
        public static bool Sprint => Input.GetKey(KeyCode.LeftShift) || Input.GetKey(KeyCode.RightShift);
        public static bool Jump => Input.GetKey(KeyCode.Space);
        public static bool Interact => Input.GetKeyDown(KeyCode.E);
        public static bool Pause => Input.GetKeyDown(KeyCode.P) || Input.GetKeyDown(KeyCode.Escape);
        public static bool Click => Input.GetMouseButtonDown(0);
#endif
    }
}
