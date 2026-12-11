using System;
using Unity.MLAgents.SideChannels;
using UnityEngine;

namespace Playtester
{
    /// <summary>
    /// Two-way channel with the Python playtester.
    /// Python to Unity: "set_bugs|1,2,5", "reset|", "reset|key", "control|1".
    /// Unity to Python: one JSON state message per step (see PlaytesterAgent.BuildState).
    /// The GUID must match playtester/env/unity_env.py.
    /// </summary>
    public class PlaytesterSideChannel : SideChannel
    {
        public static readonly Guid Id = new Guid("a1d6c1f0-6c43-4e0a-9d6b-6a1b7d2f9e11");

        public PlaytesterSideChannel() { ChannelId = Id; }

        protected override void OnMessageReceived(IncomingMessage msg)
        {
            var text = msg.ReadString();
            var parts = text.Split(new[] { '|' }, 2);
            var arg = parts.Length > 1 ? parts[1] : "";
            switch (parts[0])
            {
                case "set_bugs": BugFlags.Parse(arg); break;
                case "reset": Bootstrap.I.ResetLevel(string.IsNullOrEmpty(arg) ? null : arg); break;
                case "control": AgentFactory.ExternalControl = arg == "1"; break;
                default: Debug.LogWarning($"Playtester: unknown command {text}"); break;
            }
        }

        public void SendState(string json)
        {
            using (var msg = new OutgoingMessage())
            {
                msg.WriteString(json);
                QueueMessageToSend(msg);
            }
        }
    }
}
