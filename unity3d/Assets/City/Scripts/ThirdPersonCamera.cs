using UnityEngine;

namespace GlitchCity
{
    /// <summary>Follows behind the player at its yaw, pulled in when a wall is in the way. No smoothing, so the same
    /// state always gives the same picture (the agent's replay check relies on that).</summary>
    public sealed class ThirdPersonCamera : MonoBehaviour
    {
        public PlayerController3D target;
        public float distance = 4.5f, height = 2.2f, lookHeight = 1.5f;
        const int Mask = ~(1 << CityBuilder.PlayerLayer);

        void LateUpdate()
        {
            if (target == null) return;
            var rot = Quaternion.Euler(0, target.yaw, 0);
            Vector3 pivot = target.transform.position + Vector3.up * lookHeight;
            Vector3 wanted = target.transform.position + Vector3.up * height - rot * Vector3.forward * distance;
            Vector3 dir = wanted - pivot;
            float len = dir.magnitude;
            if (Physics.SphereCast(pivot, 0.2f, dir / len, out var hit, len, Mask, QueryTriggerInteraction.Ignore))
                wanted = pivot + dir / len * Mathf.Max(0.3f, hit.distance - 0.1f);
            transform.position = wanted;
            transform.LookAt(pivot + rot * Vector3.forward * 1.5f);
        }
    }
}
