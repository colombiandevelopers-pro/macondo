/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * Chipmunk Lab: a deliberately small, documented bridge from Maco to
 * Chipmunk2D. GPL-2.0; Chipmunk itself is MIT (see CHIPMUNK_LICENSE.txt).
 *
 * Each MACONDO_PLUGIN_EXPORT function below has the Macondo named-function
 * signature: int16_t function(void *state, int16_t a, int16_t b). The VM
 * obtains state from create() once per imported library, resolves the exported
 * names once at startup and passes the same state on each synchronous call.
 * Maco never receives raw pointers. It addresses bodies and links by index.
 * Coordinates and other values returned to Maco are signed 16-bit integers;
 * Chipmunk performs the actual simulation using its native floating point.
 *
 * This is a sample bridge, NOT a complete binding to every Chipmunk API.
 */
#include "../../../src/vm/native_plugin.h"
#include <chipmunk/chipmunk.h>
#include <stdlib.h>
#include <string.h>

#define MAX_BODIES 20
#define MAX_SHAPES 32
#define MAX_LINKS 12
#define WIDTH 320
#define FLOOR_Y 210

typedef struct {
    cpSpace *space;
    cpBody *bodies[MAX_BODIES];
    int sprites[MAX_BODIES];
    cpShape *shapes[MAX_SHAPES];
    cpConstraint *constraints[MAX_LINKS];
    cpBody *link_a[MAX_LINKS], *link_b[MAX_LINKS];
    cpVect anchor_a[MAX_LINKS], anchor_b[MAX_LINKS];
    cpBody *platform;
    int body_count, shape_count, link_count;
    int scene, contacts, sensors, filtered_contacts, point_hit, segment_hit;
} Lab;

/* The handler runs inside cpSpaceStep; do not mutate the space here. Sensors
 * still report callbacks, but Chipmunk does not produce physical impulses. */
static cpBool on_contact(cpArbiter *arb, cpSpace *space, cpDataPointer user) {
    Lab *lab = (Lab *)user;
    cpShape *a, *b;
    (void)space;
    cpArbiterGetShapes(arb, &a, &b);
    if (lab->contacts < 32767) lab->contacts++;
    if ((cpShapeGetSensor(a) || cpShapeGetSensor(b)) && lab->sensors < 32767) lab->sensors++;
    /* Type 3 shapes share a nonzero collision group in scene 5. They must not
       generate a contact with each other, even though they start overlapping. */
    if (cpShapeGetCollisionType(a) == 3 && cpShapeGetCollisionType(b) == 3 && lab->filtered_contacts < 32767)
        lab->filtered_contacts++;
    return cpTrue;
}

/* Destroy in dependency order: constraints, shapes, bodies, then the space.
 * Static geometry belongs to the space's static body, which we do not free. */
static void clear_scene(Lab *lab) {
    int i;
    if (!lab->space) return;
    for (i = 0; i < lab->link_count; i++) {
        cpSpaceRemoveConstraint(lab->space, lab->constraints[i]);
        cpConstraintFree(lab->constraints[i]);
    }
    for (i = 0; i < lab->shape_count; i++) {
        cpSpaceRemoveShape(lab->space, lab->shapes[i]);
        cpShapeFree(lab->shapes[i]);
    }
    for (i = 0; i < lab->body_count; i++) {
        cpSpaceRemoveBody(lab->space, lab->bodies[i]);
        cpBodyFree(lab->bodies[i]);
    }
    cpSpaceFree(lab->space);
    lab->space = NULL;
    lab->body_count = lab->shape_count = lab->link_count = 0;
    lab->platform = NULL;
}

static cpShape *add_shape(Lab *lab, cpShape *shape) {
    if (lab->shape_count >= MAX_SHAPES) { cpShapeFree(shape); return NULL; }
    lab->shapes[lab->shape_count++] = cpSpaceAddShape(lab->space, shape);
    return shape;
}

/* sprite 1 = ball, 2 = box, 3 = controllable ball, 6 = platform. */
static cpBody *add_dynamic(Lab *lab, int x, int y, int sprite, cpFloat mass,
                           cpFloat elasticity, cpFloat friction) {
    cpBody *body;
    cpShape *shape;
    cpFloat moment = sprite == 2 ? cpMomentForBox(mass, 16, 16) : cpMomentForCircle(mass, 0, 8, cpvzero);
    if (lab->body_count >= MAX_BODIES || lab->shape_count >= MAX_SHAPES) return NULL;
    body = cpSpaceAddBody(lab->space, cpBodyNew(mass, moment));
    cpBodySetPosition(body, cpv(x, y));
    shape = sprite == 2 ? cpBoxShapeNew(body, 16, 16, 0) : cpCircleShapeNew(body, 8, cpvzero);
    shape = add_shape(lab, shape);
    cpShapeSetElasticity(shape, elasticity);
    cpShapeSetFriction(shape, friction);
    lab->bodies[lab->body_count] = body;
    lab->sprites[lab->body_count++] = sprite;
    return body;
}

static void add_link(Lab *lab, cpConstraint *joint, cpBody *a, cpBody *b, cpVect aa, cpVect ab) {
    int i = lab->link_count;
    if (i >= MAX_LINKS) { cpConstraintFree(joint); return; }
    lab->constraints[i] = cpSpaceAddConstraint(lab->space, joint);
    lab->link_a[i] = a; lab->link_b[i] = b;
    lab->anchor_a[i] = aa; lab->anchor_b[i] = ab;
    lab->link_count++;
}

static void *lab_create(void) { return calloc(1, sizeof(Lab)); }
static void lab_destroy(void *state) { Lab *lab = (Lab *)state; if (lab) { clear_scene(lab); free(lab); } }

/* scene: 0 menu/clean up, 1..5 demos. Rebuilding the space also resets metrics.
 * Return 1 on success, 0 for an invalid scene or allocation failure. */
MACONDO_PLUGIN_EXPORT int16_t lab_open(void *state, int16_t scene, int16_t unused) {
    Lab *lab = (Lab *)state;
    cpBody *ground, *body, *previous;
    cpShape *shape;
    int i;
    (void)unused;
    if (!lab || scene < 0 || scene > 5) return 0;
    clear_scene(lab);
    memset(lab, 0, sizeof(*lab));
    lab->scene = scene;
    if (!scene) return 1;
    lab->space = cpSpaceNew();
    if (!lab->space) return 0;
    cpSpaceSetGravity(lab->space, cpv(0, 450));
    cpSpaceSetIterations(lab->space, 15);
    cpCollisionHandler *handler = cpSpaceAddDefaultCollisionHandler(lab->space);
    handler->beginFunc = on_contact;
    handler->userData = lab;
    ground = cpSpaceGetStaticBody(lab->space);
    shape = add_shape(lab, cpSegmentShapeNew(ground, cpv(8, FLOOR_Y), cpv(312, FLOOR_Y), 2));
    cpShapeSetFriction(shape, 0.9);
    cpShapeSetElasticity(shape, 0.8);
    add_shape(lab, cpSegmentShapeNew(ground, cpv(8, 48), cpv(8, FLOOR_Y), 2));
    add_shape(lab, cpSegmentShapeNew(ground, cpv(312, 48), cpv(312, FLOOR_Y), 2));

    if (scene == 1) {
        /* Different masses and restitution. All balls collide with each other. */
        add_dynamic(lab, 35, 155, 3, 1, 0.4, 0.8);
        for (i = 0; i < 7; i++)
            add_dynamic(lab, 95 + (i % 4) * 40, 65 + (i / 4) * 34, 1,
                        0.5 + 0.3 * i, 0.25 + 0.1 * (i % 5), 0.4);
    } else if (scene == 2) {
        /* A stack of box shapes demonstrates contacts, mass and friction. */
        add_dynamic(lab, 35, 155, 3, 2, 0.1, 0.8);
        for (i = 0; i < 8; i++)
            add_dynamic(lab, 180 + (i % 2) * 17, 200 - (i / 2) * 17, 2, 1 + (i % 2), 0.0, 0.9);
    } else if (scene == 3) {
        /* A pivot, three pin joints and a damped spring form a chain.
         * Draw anchors separately using lab_link_x/y; the physics doesn't
         * depend on Macondo's rendering. */
        previous = add_dynamic(lab, 160, 75, 3, 1, 0.1, 0.5);
        add_link(lab, cpPivotJointNew(ground, previous, cpv(160, 62)), ground, previous, cpv(160, 62), cpv(0, -13));
        for (i = 0; i < 4; i++) {
            body = add_dynamic(lab, 160, 100 + i * 25, i == 3 ? 2 : 1, 1, 0.1, 0.5);
            if (i == 3) add_link(lab, cpDampedSpringNew(previous, body, cpvzero, cpvzero, 25, 180, 8), previous, body, cpvzero, cpvzero);
            else add_link(lab, cpPinJointNew(previous, body, cpvzero, cpvzero), previous, body, cpvzero, cpvzero);
            previous = body;
        }
    } else if (scene == 4) {
        /* A static sensor triggers callbacks without blocking the falling balls.
         * lab_step also performs point and segment queries on this scene. */
        add_dynamic(lab, 35, 155, 3, 1, 0.2, 0.5);
        shape = add_shape(lab, cpCircleShapeNew(ground, 28, cpv(160, 145)));
        cpShapeSetSensor(shape, cpTrue);
        cpShapeSetCollisionType(shape, 2);
        for (i = 0; i < 5; i++) add_dynamic(lab, 145 + (i % 2) * 23, 58 + i * 20, 1, 1, 0.1, 0.3);
    } else {
        /* Same nonzero group: overlapping circles do not collide with each
         * other, but still interact with the ground and the kinematic body. */
        add_dynamic(lab, 35, 155, 3, 1, 0.2, 0.5);
        for (i = 0; i < 2; i++) {
            add_dynamic(lab, 160, 75, 1, 1, 0.2, 0.4);
            shape = lab->shapes[lab->shape_count - 1];
            cpShapeSetCollisionType(shape, 3);
            cpShapeSetFilter(shape, cpShapeFilterNew(1, CP_ALL_CATEGORIES, CP_ALL_CATEGORIES));
        }
        add_dynamic(lab, 215, 75, 2, 1, 0.1, 0.8);
        body = cpSpaceAddBody(lab->space, cpBodyNewKinematic());
        cpBodySetPosition(body, cpv(100, 170));
        cpBodySetVelocity(body, cpv(70, 0));
        shape = add_shape(lab, cpBoxShapeNew(body, 64, 8, 0));
        cpShapeSetFriction(shape, 0.9);
        lab->platform = body;
        lab->bodies[lab->body_count] = body;
        lab->sprites[lab->body_count++] = 6;
    }
    return 1;
}

/* a is horizontal input -1/0/1; b is a one-shot upward impulse. */
MACONDO_PLUGIN_EXPORT int16_t lab_step(void *state, int16_t a, int16_t b) {
    Lab *lab = (Lab *)state;
    if (!lab || !lab->space || !lab->body_count) return 0;
    cpBody *player = lab->bodies[0];
    cpVect velocity = cpBodyGetVelocity(player);
    velocity.x = a < 0 ? -110 : a > 0 ? 110 : 0;
    cpBodySetVelocity(player, velocity);
    if (b) cpBodyApplyImpulseAtLocalPoint(player, cpv(0, -160), cpvzero);
    if (lab->platform) {
        cpVect p = cpBodyGetPosition(lab->platform);
        if (p.x < 65) cpBodySetVelocity(lab->platform, cpv(70, 0));
        else if (p.x > 255) cpBodySetVelocity(lab->platform, cpv(-70, 0));
    }
    cpSpaceStep(lab->space, 1.0 / 60.0);
    if (lab->scene == 4 || lab->scene == 5) {
        cpPointQueryInfo point;
        cpSegmentQueryInfo segment;
        lab->point_hit = cpSpacePointQueryNearest(lab->space, cpv(160, 145), 8, CP_SHAPE_FILTER_ALL, &point) != NULL;
        lab->segment_hit = cpSpaceSegmentQueryFirst(lab->space, cpv(20, 145), cpv(300, 145), 0, CP_SHAPE_FILTER_ALL, &segment) != NULL;
    }
    return 1;
}

/* Indexed body accessors return sprite/top-left position, so Maco can render
 * every body without knowing Chipmunk structs. Invalid indexes return -1. */
MACONDO_PLUGIN_EXPORT int16_t lab_count(void *state, int16_t a, int16_t b) {
    Lab *lab = (Lab *)state; (void)a; (void)b; return lab ? (int16_t)lab->body_count : 0;
}
MACONDO_PLUGIN_EXPORT int16_t lab_sprite(void *state, int16_t i, int16_t unused) {
    Lab *lab = (Lab *)state; (void)unused;
    return lab && i >= 0 && i < lab->body_count ? (int16_t)lab->sprites[i] : -1;
}
MACONDO_PLUGIN_EXPORT int16_t lab_x(void *state, int16_t i, int16_t unused) {
    Lab *lab = (Lab *)state; (void)unused;
    if (!lab || i < 0 || i >= lab->body_count) return -1;
    return (int16_t)cpBodyGetPosition(lab->bodies[i]).x - (lab->sprites[i] == 6 ? 32 : 8);
}
MACONDO_PLUGIN_EXPORT int16_t lab_y(void *state, int16_t i, int16_t unused) {
    Lab *lab = (Lab *)state; (void)unused;
    if (!lab || i < 0 || i >= lab->body_count) return -1;
    return (int16_t)cpBodyGetPosition(lab->bodies[i]).y - (lab->sprites[i] == 6 ? 4 : 8);
}

/* Metric selector: 0 contact begins, 1 sensor begins, 2 point-query hit,
 * 3 segment-query hit, 4 forbidden filtered-group contacts, 5 joint count. */
MACONDO_PLUGIN_EXPORT int16_t lab_metric(void *state, int16_t which, int16_t unused) {
    Lab *lab = (Lab *)state; (void)unused;
    if (!lab) return -1;
    switch (which) {
    case 0: return (int16_t)lab->contacts;
    case 1: return (int16_t)lab->sensors;
    case 2: return (int16_t)lab->point_hit;
    case 3: return (int16_t)lab->segment_hit;
    case 4: return (int16_t)lab->filtered_contacts;
    case 5: return (int16_t)lab->link_count;
    default: return -1;
    }
}

/* Interpolate five debug dots along each actual joint's world-space anchors.
 * index is the joint, part is 0..4. Subtract 2 for the 4x4 dot sprite. */
static int16_t link_coordinate(Lab *lab, int index, int part, int y) {
    cpVect a, b, p;
    if (!lab || index < 0 || index >= lab->link_count || part < 0 || part > 4) return -1;
    a = cpBodyLocalToWorld(lab->link_a[index], lab->anchor_a[index]);
    b = cpBodyLocalToWorld(lab->link_b[index], lab->anchor_b[index]);
    p = cpvlerp(a, b, part / 4.0);
    return (int16_t)(y ? p.y : p.x) - 2;
}
MACONDO_PLUGIN_EXPORT int16_t lab_link_x(void *state, int16_t index, int16_t part) { return link_coordinate((Lab *)state, index, part, 0); }
MACONDO_PLUGIN_EXPORT int16_t lab_link_y(void *state, int16_t index, int16_t part) { return link_coordinate((Lab *)state, index, part, 1); }

/* Keep the original operation-based ABI available alongside named exports. */
static int16_t legacy_call(void *state, uint8_t op, int16_t a, int16_t b) {
    switch (op) {
    case 0: return lab_step(state, a, b);
    case 1: return lab_x(state, a, b);
    case 2: return lab_y(state, a, b);
    case 3: return lab_open(state, a, b);
    default: return -1;
    }
}
static const MacondoPluginV1 api = {MACONDO_PLUGIN_ABI_VERSION, sizeof(MacondoPluginV1), lab_create, lab_destroy, legacy_call};
MACONDO_PLUGIN_EXPORT const MacondoPluginV1 *macondo_plugin_v1(void) { return &api; }
