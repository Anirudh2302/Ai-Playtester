using UnityEngine;

namespace Playtester
{
    /// <summary>A named trigger area. The player reports the zone it stands in to the playtester.</summary>
    [RequireComponent(typeof(BoxCollider2D))]
    public class Zone : MonoBehaviour
    {
        public string zoneName = "main";
        public int priority;

        void Reset() => GetComponent<BoxCollider2D>().isTrigger = true;
    }
}
