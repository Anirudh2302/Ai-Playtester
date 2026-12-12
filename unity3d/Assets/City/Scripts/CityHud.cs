using AiPlaytester;
using UnityEngine;

namespace GlitchCity
{
    /// <summary>On-screen HUD (IMGUI, so it needs no canvas). It is part of what the agent's vision model sees.</summary>
    public sealed class CityHud : MonoBehaviour
    {
        public CityGame game;
        GUIStyle box, big, small;
        Texture2D dim;

        void OnGUI()
        {
            if (game == null || game.player == null) return;
            float u = Screen.height / 720f;
            box ??= new GUIStyle(GUI.skin.box) { alignment = TextAnchor.MiddleLeft };
            big ??= new GUIStyle(GUI.skin.label) { alignment = TextAnchor.MiddleCenter, fontStyle = FontStyle.Bold };
            small ??= new GUIStyle(GUI.skin.label);
            box.fontSize = Mathf.RoundToInt(30 * u);   // readable after the agent's 512x288 downscale
            box.padding = new RectOffset((int)(12 * u), (int)(12 * u), (int)(6 * u), (int)(6 * u));
            big.fontSize = Mathf.RoundToInt(56 * u);
            small.fontSize = Mathf.RoundToInt(15 * u);

            GUI.Box(new Rect(12 * u, 12 * u, 640 * u, 56 * u),
                    $"Coins {game.coins}    Key {(game.hasKey ? "yes" : "no")}    {game.zone}", box);

            string use = game.NearbyUse();
            if (use != null && !game.paused)
                GUI.Box(new Rect(Screen.width / 2f - 260 * u, Screen.height - 130 * u, 520 * u, 56 * u), "[E] " + use, box);

            if (!PlaytesterHost.AgentConnected)
                GUI.Label(new Rect(12 * u, Screen.height - 34 * u, 900 * u, 26 * u),
                          "WASD move   mouse / arrows turn (click to grab mouse)   Shift sprint   Space jump   E use   P pause", small);

            if (game.paused)
            {
                if (dim == null) { dim = new Texture2D(1, 1); dim.SetPixel(0, 0, new Color(0, 0, 0, 0.55f)); dim.Apply(); }
                GUI.DrawTexture(new Rect(0, 0, Screen.width, Screen.height), dim);
                GUI.Label(new Rect(0, 0, Screen.width, Screen.height), "PAUSED", big);
            }
        }
    }
}
