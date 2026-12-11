using UnityEngine;

namespace Playtester
{
    /// <summary>
    /// Platformer controller. Input arrives as one of the 8 discrete actions, from the keyboard
    /// or from the PlaytesterAgent, so humans and agents play the exact same way.
    /// </summary>
    [RequireComponent(typeof(Rigidbody2D), typeof(BoxCollider2D))]
    public class PlayerController2D : MonoBehaviour
    {
        public const int Noop = 0, Left = 1, Right = 2, Jump = 3, LeftJump = 4, RightJump = 5, Interact = 6, Pause = 7;

        public float runSpeed = 6f, jumpSpeed = 18.5f; // 17 only reached ~3.0 tiles at the 15 Hz physics step: the 3-tile wall was impassable
        public Vector2 spawn;
        public bool InputLocked { get; private set; }
        public bool Grounded { get; private set; }
        public string CurrentZone { get; private set; } = "main";

        Rigidbody2D rb;
        BoxCollider2D box;
        int pendingAction;
        bool respawnedOnce;

        void Awake()
        {
            rb = GetComponent<Rigidbody2D>();
            box = GetComponent<BoxCollider2D>();
            rb.freezeRotation = true;
            rb.gravityScale = 40f / 9.81f;
            // 15 Hz physics + fast falls tunnelled the player into the floor; sweep collisions instead.
            rb.collisionDetectionMode = CollisionDetectionMode2D.Continuous;
            rb.interpolation = RigidbodyInterpolation2D.Interpolate;
        }

        /// <summary>Queue one action for the next physics step.</summary>
        public void Command(int action)
        {
            // One-shot actions (pause, interact) survive until the next physics step consumes them.
            if (pendingAction == Pause || pendingAction == Interact) return;
            pendingAction = action;
        }

        void FixedUpdate()
        {
            var gs = GameState.I;
            int action = pendingAction;
            pendingAction = Noop;

            if (action == Pause && !gs.Crashed)
            {
                // Seeded bug 4: pausing while airborne leaves input locked after unpausing.
                if (!gs.Paused && !Grounded && BugFlags.On(BugFlags.PauseSoftlock)) InputLocked = true;
                gs.Paused = !gs.Paused;
                gs.Emit("pause_toggled", "paused", gs.Paused);
            }
            rb.simulated = !gs.Paused && !gs.Crashed;
            if (!rb.simulated) return;

            Grounded = false;
            var size = Vector2.Scale(box.size, transform.lossyScale) * 0.95f;
            foreach (var h in Physics2D.BoxCastAll(rb.position, size, 0f, Vector2.down, 0.08f))
                if (h.collider != box && !h.collider.isTrigger) { Grounded = true; break; }

            float move = 0f; bool jump = false;
            if (!InputLocked)
            {
                move = (action == Left || action == LeftJump) ? -1f : (action == Right || action == RightJump) ? 1f : 0f;
                jump = action == Jump || action == LeftJump || action == RightJump;
            }
            // Seeded bug 3: the narrow notch traps the player completely.
            if (CurrentZone == "trap" && BugFlags.On(BugFlags.CornerTrap)) { move = 0f; jump = false; rb.linearVelocity = Vector2.zero; }

            var v = rb.linearVelocity;
            v.x = move * runSpeed;
            if (jump && Grounded) v.y = jumpSpeed;
            rb.linearVelocity = v;

            if (transform.position.y < gs.Bounds.yMin - 1f && !BugFlags.On(BugFlags.NoKillPlane)) Die("fell");
        }

        public void Die(string cause)
        {
            var gs = GameState.I;
            gs.Deaths++;
            gs.Emit("death", "cause", cause);
            var target = spawn;
            // Seeded bug 11: after the first death the respawn point is placed over the pit.
            if (respawnedOnce && BugFlags.On(BugFlags.RespawnInHazard))
                target = Bootstrap.I.Level.TryTeleport("pit", out var pit) ? pit : spawn + new Vector2(7.5f, 0f);
            respawnedOnce = true;
            transform.position = target;
            rb.linearVelocity = Vector2.zero;
        }

        public void ResetPlayer(Vector2 at)
        {
            InputLocked = false;
            respawnedOnce = false;
            transform.position = at;
            rb.linearVelocity = Vector2.zero;
        }

        void OnTriggerStay2D(Collider2D other)
        {
            var z = other.GetComponent<Zone>();
            if (z != null && (CurrentZone == "main" || z.zoneName != "main")) CurrentZone = z.zoneName;
        }

        void OnTriggerExit2D(Collider2D other)
        {
            var z = other.GetComponent<Zone>();
            if (z != null && z.zoneName == CurrentZone) CurrentZone = "main";
        }

        int insideFrames;
        readonly Collider2D[] overlaps = new Collider2D[8];

        void LateUpdate()
        {
            // Inside solid level geometry (e.g. pushed into the ceiling) is reported as its own zone.
            // Only static level tiles count, the probe is the inner half of the collider, and it must
            // persist for a few frames so a fast landing or a moving platform is not reported.
            var b = box.bounds;
            int n = Physics2D.OverlapBox((Vector2)b.center, (Vector2)b.size * 0.5f, 0f, new ContactFilter2D().NoFilter(), overlaps);
            bool inside = false;
            for (int i = 0; i < n; i++)
            {
                var c = overlaps[i];
                if (c == box || c.isTrigger || !c.enabled) continue;
                if (c.gameObject.name != "tile" && c.gameObject.name != "door") continue;
                // Resting contacts sink a little with a 15 Hz physics step; only deep overlap is clipping.
                var d = box.Distance(c);
                if (d.isOverlapped && -d.distance > 0.3f) { inside = true; break; }
            }
            insideFrames = inside ? insideFrames + 1 : 0;
            if (insideFrames >= 3) CurrentZone = "inside_geometry";
            else if (CurrentZone == "inside_geometry") CurrentZone = "main";
        }
    }
}
