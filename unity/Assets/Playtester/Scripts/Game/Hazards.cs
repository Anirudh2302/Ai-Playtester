using UnityEngine;

namespace Playtester
{
    /// <summary>Patrolling enemy. Touching it kills the player.</summary>
    public class Enemy : MonoBehaviour
    {
        public float range = 1.5f, speed = 2f;
        Vector3 origin;
        SpriteRenderer sr;

        void Start()
        {
            origin = transform.position;
            sr = GetComponent<SpriteRenderer>();
            BugFlags.Changed += Skin;
            Skin();
        }

        void OnDestroy() => BugFlags.Changed -= Skin;

        // Seeded bug 9: the enemy renders with the missing-texture checkerboard.
        void Skin() { if (sr) { sr.sprite = BugFlags.On(BugFlags.MissingTexture) ? Art.Checker : Art.Square;
                                sr.color = BugFlags.On(BugFlags.MissingTexture) ? Color.white : new Color(0.45f, 0.2f, 0.6f); } }

        void FixedUpdate()
        {
            if (GameState.I.Paused || GameState.I.Crashed) return;
            transform.position = origin + Vector3.right * Mathf.Sin(Time.fixedTime * speed) * range;
        }

        void OnTriggerEnter2D(Collider2D other)
        {
            var p = other.GetComponent<PlayerController2D>();
            if (p) p.Die("enemy");
        }
    }

    /// <summary>Platform moving up and down. Seeded bug 10 extends its path into the ceiling.</summary>
    [RequireComponent(typeof(Rigidbody2D))]
    public class MovingPlatform : MonoBehaviour
    {
        public float travel = 2.5f, speed = 0.8f;
        Rigidbody2D rb;
        Vector2 origin;

        void Start()
        {
            rb = GetComponent<Rigidbody2D>();
            rb.bodyType = RigidbodyType2D.Kinematic;
            origin = rb.position;
        }

        void FixedUpdate()
        {
            if (GameState.I.Paused || GameState.I.Crashed) return;
            float t = BugFlags.On(BugFlags.PlatformCeiling) ? travel + 1.3f : travel;
            rb.MovePosition(origin + Vector2.up * (Mathf.PingPong(Time.fixedTime * speed, 1f) * t));
        }
    }

    /// <summary>Decorative particles. Seeded bug 8 spawns far too many and simulates the CPU cost.</summary>
    public class ParticleGarden : MonoBehaviour
    {
        ParticleSystem ps;
        PlayerController2D player;

        void Start()
        {
            ps = gameObject.AddComponent<ParticleSystem>();
            var r = GetComponent<ParticleSystemRenderer>();
            r.material = new Material(Shader.Find("Sprites/Default"));
            var main = ps.main;
            main.startSize = 0.08f; main.startSpeed = 0.5f; main.startLifetime = 2f;
            var shape = ps.shape; shape.shapeType = ParticleSystemShapeType.Box; shape.scale = new Vector3(4, 3, 0);
            player = FindFirstObjectByType<PlayerController2D>();
        }

        void Update()
        {
            bool bug = BugFlags.On(BugFlags.ParticleSpam);
            var main = ps.main; main.maxParticles = bug ? 200000 : 200;
            var em = ps.emission; em.rateOverTime = bug ? 50000 : 20;
            if (bug && player && player.CurrentZone == "particle_garden")
            {
                // Make the drop reliable on fast GPUs too: burn ~45 ms of CPU per frame.
                var sw = System.Diagnostics.Stopwatch.StartNew();
                while (sw.ElapsedMilliseconds < 45) { }
            }
        }
    }
}
