using System.Collections.Generic;
using UnityEngine;

namespace GlitchCity
{
    /// <summary>Third-person player on a CharacterController. Written for this project (no Starter Assets).
    /// The same numbers as the Python mock: walk 4 m/s, sprint 8, jump 7, gravity 20.</summary>
    [RequireComponent(typeof(CharacterController))]
    public sealed class PlayerController3D : MonoBehaviour
    {
        public float walk = 4f, sprint = 8f, jump = 7f, gravity = 20f;
        public float yaw;
        public Vector3 velocity;
        public bool grounded;
        public CharacterController controller;

        /// <summary>Walls touched since the last ClearContacts, with whether anything visible is there.</summary>
        public readonly List<KeyValuePair<string, bool>> contacts = new List<KeyValuePair<string, bool>>();

        public static PlayerController3D Create(CityLayout L, Transform parent)
        {
            var go = new GameObject("Player") { layer = CityBuilder.PlayerLayer };
            go.transform.SetParent(parent, false);
            var cc = go.AddComponent<CharacterController>();
            cc.radius = L.radius;
            cc.height = L.height;
            cc.center = new Vector3(0, L.height / 2, 0);
            cc.stepOffset = 0.3f;
            cc.skinWidth = 0.04f;
            cc.slopeLimit = 45f;
            cc.minMoveDistance = 0f;
            var p = go.AddComponent<PlayerController3D>();
            p.controller = cc;
            p.walk = L.walk; p.sprint = L.sprint; p.jump = L.jump; p.gravity = L.gravity;

            var body = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            Object.Destroy(body.GetComponent<Collider>());
            body.name = "body";
            body.layer = CityBuilder.PlayerLayer;
            body.transform.SetParent(go.transform, false);
            body.transform.localPosition = new Vector3(0, L.height / 2, 0);
            body.transform.localScale = new Vector3(L.radius * 2, L.height / 2, L.radius * 2);
            body.GetComponent<Renderer>().sharedMaterial = CityBuilder.Mat("player");
            var visor = GameObject.CreatePrimitive(PrimitiveType.Cube);
            Object.Destroy(visor.GetComponent<Collider>());
            visor.name = "visor";
            visor.layer = CityBuilder.PlayerLayer;
            visor.transform.SetParent(go.transform, false);
            visor.transform.localPosition = new Vector3(0, L.height - 0.3f, L.radius - 0.05f);
            visor.transform.localScale = new Vector3(0.5f, 0.15f, 0.2f);
            visor.GetComponent<Renderer>().sharedMaterial = CityBuilder.Mat("visor");
            return p;
        }

        public void Teleport(Vector3 position, float newYaw)
        {
            controller.enabled = false;
            transform.position = position;
            controller.enabled = true;
            yaw = newYaw;
            velocity = Vector3.zero;
            grounded = false;
            transform.rotation = Quaternion.Euler(0, yaw, 0);
            Physics.SyncTransforms();
        }

        /// <summary>One frame of movement. move.x strafes, move.y goes forward, both in -1..1, relative to yaw.</summary>
        public void Simulate(float dt, Vector2 move, bool sprinting, bool jumpHeld, bool holdHorizontal)
        {
            if (move.sqrMagnitude > 1f) move.Normalize();
            var rot = Quaternion.Euler(0, yaw, 0);
            if (grounded)
            {
                Vector3 h = (rot * Vector3.forward * move.y + rot * Vector3.right * move.x) * (sprinting ? sprint : walk);
                velocity.x = h.x;
                velocity.z = h.z;
                if (jumpHeld) { velocity.y = jump; grounded = false; }
            }
            if (holdHorizontal) velocity.x = velocity.z = 0f;
            velocity.y -= gravity * dt;
            var flags = controller.Move(velocity * dt);
            grounded = (flags & CollisionFlags.Below) != 0;
            if (grounded && velocity.y < 0) velocity.y = -1f;  // keep pressing into the floor so isGrounded stays stable
            if ((flags & CollisionFlags.Above) != 0 && velocity.y > 0) velocity.y = 0f;
            transform.rotation = rot;
        }

        public void ClearContacts() => contacts.Clear();

        void OnControllerColliderHit(ControllerColliderHit hit)
        {
            if (hit.normal.y > 0.7f) return;   // the floor is not a contact
            string name = hit.collider.name;
            foreach (var c in contacts) if (c.Key == name) return;
            var r = hit.collider.GetComponentInChildren<Renderer>();
            contacts.Add(new KeyValuePair<string, bool>(name, r != null && r.enabled && r.gameObject.activeInHierarchy));
        }
    }
}
