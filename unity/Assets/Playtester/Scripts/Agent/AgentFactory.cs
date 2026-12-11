using System;
using Unity.MLAgents;
using Unity.MLAgents.Actuators;
using Unity.MLAgents.Policies;
using Unity.MLAgents.Sensors;
using Unity.MLAgents.SideChannels;
using UnityEngine;

namespace Playtester
{
    /// <summary>Adds the ML-Agents components to the player from code (no prefab setup needed).</summary>
    public static class AgentFactory
    {
        /// <summary>True when Python or the trained explorer drives the player (keyboard is ignored).</summary>
        public static bool ExternalControl;
        public static PlaytesterSideChannel Channel { get; private set; }
        public static PlaytesterAgent Agent { get; private set; }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { ExternalControl = false; Agent = null; }

        public static bool HasArg(string name) => Array.IndexOf(Environment.GetCommandLineArgs(), name) >= 0;

        public static void Attach(GameObject player, Camera cam)
        {
            // Re-register every play session (the Academy may have released it when the last one ended).
            if (Channel != null) SideChannelManager.UnregisterSideChannel(Channel);
            Channel = new PlaytesterSideChannel();
            SideChannelManager.RegisterSideChannel(Channel);
            ExternalControl = Academy.Instance.IsCommunicatorOn;

            var bp = player.AddComponent<BehaviorParameters>();
            bp.BehaviorName = "Playtester";
            bp.BrainParameters.VectorObservationSize = PlaytesterAgent.VectorSize;
            bp.BrainParameters.ActionSpec = ActionSpec.MakeDiscrete(8);
            // Explorer model (trained ONNX) for local demo play: Assets/Playtester/Resources/explorer.onnx
            var model = Resources.Load<Unity.InferenceEngine.ModelAsset>("explorer");
            if (model != null && HasArg("-explorer")) { bp.Model = model; ExternalControl = true; }

            // Training uses vector observations only; playtesting adds the screen for the vision LLM.
            if (!HasArg("-nocamera"))
            {
                var cs = player.AddComponent<CameraSensorComponent>();
                cs.Camera = cam;
                cs.SensorName = "screen";
                cs.Width = 528;
                cs.Height = 176;
                cs.Grayscale = false;
                cs.RuntimeCameraEnable = true; // ML-Agents disables the sensor camera by default; keep it on screen
            }

            Agent = player.AddComponent<PlaytesterAgent>();
            var dr = player.AddComponent<DecisionRequester>();
            dr.DecisionPeriod = 1;
        }
    }
}
