using UnityEngine;

namespace Playtester
{
    public class Coin : MonoBehaviour
    {
        public bool cursed; // the one coin affected by seeded bug 6

        void OnTriggerEnter2D(Collider2D other)
        {
            if (!other.GetComponent<PlayerController2D>()) return;
            GameState.I.AddCoin(!(cursed && BugFlags.On(BugFlags.CoinNoCount)));
            gameObject.SetActive(false);
        }
    }

    public class KeyPickup : MonoBehaviour
    {
        bool consumed;

        void OnTriggerEnter2D(Collider2D other)
        {
            if (!other.GetComponent<PlayerController2D>()) return;
            if (consumed)
                // Seeded bug 5: the key was never removed, so a second pickup hits a consumed object.
                throw new System.NullReferenceException("KeyPickup.OnTriggerEnter2D: key already consumed");
            consumed = true;
            GameState.I.HasKey = true;
            GameState.I.Emit("key_collected");
            if (!BugFlags.On(BugFlags.KeyCrash)) gameObject.SetActive(false);
        }
    }

    public class Door : MonoBehaviour
    {
        void OnCollisionEnter2D(Collision2D c)
        {
            if (!c.collider.GetComponent<PlayerController2D>()) return;
            bool fromRight = c.transform.position.x > transform.position.x;
            // Seeded bug 7: the door opens without the key when touched from the right.
            if (GameState.I.HasKey || (fromRight && BugFlags.On(BugFlags.DoorNoKey)))
            {
                GameState.I.Emit("door_opened", "had_key", GameState.I.HasKey);
                foreach (var d in FindObjectsByType<Door>(FindObjectsSortMode.None)) d.gameObject.SetActive(false);
            }
        }
    }

    public class Exit : MonoBehaviour
    {
        void OnTriggerEnter2D(Collider2D other)
        {
            if (!other.GetComponent<PlayerController2D>() || GameState.I.LevelComplete) return;
            GameState.I.LevelComplete = true;
            GameState.I.Emit("level_complete");
        }
    }

    public class Checkpoint : MonoBehaviour
    {
        void OnTriggerEnter2D(Collider2D other)
        {
            var p = other.GetComponent<PlayerController2D>();
            if (p == null) return;
            p.spawn = transform.position;
            GameState.I.Emit("checkpoint");
        }
    }
}
