"""Instanced miniature battlefield, rendered offscreen on Mesa EGL."""

from math import sin, cos, pi, radians
import numpy as np
import moderngl as gl
from pyrr import Matrix44 as M

SHOTS = "valley keep cavalry march ridge watch river timber riders wait crossing spears charge trap blocked shield retreat banner bridge sunset".split()
VS = """#version 330
in vec3 position,normal,color;
in vec4 origin;
uniform mat4 vp;
uniform float t,heading,pace,tilt;
uniform int mode;
out vec3 p,N,C;
mat2 rot(float b){return mat2(cos(b),sin(b),-sin(b),cos(b));}
void main(){
 vec3 a=position;N=normal;C=color;
 float ph=t*(mode==2?10.:13.)+origin.w*83.;
 if(mode==1||mode==2){
 float w=1.-smoothstep(.0,mode==2?.175:.13,a.z);
 float side=sign(a.x)*(mode==2?sign(a.y):1.);
 a.y+=pace*w*sin(ph)*side*(mode==2?.084:.05);
 a.z+=pace*(w*max(0.,cos(ph)*side)*.047+.006*(1.-w)*sin(2.*ph));
 if(mode==1 && a.x<-.081){a.yz=rot(tilt)*(a.yz-vec2(-.05,.19))+vec2(-.05,.19);}
 if(mode==2){a.z+=sin(ph)*.014*smoothstep(.11,.22,-a.y);a.x+=.032*sin(5.*t+a.z*17.)*smoothstep(.14,.23,a.y);}
 }
 if(mode==3){a.y+=a.x*.19*sin(5.*t-17.*a.x);a.z+=a.x*.08*cos(4.*t-15.*a.x);}
 if(mode==4)a.x+=a.z*a.z*.018*sin(2.*t+origin.x);
 if(mode==5)a.z+=.11*a.x*sin(t*4.)+.16*a.y*cos(t*3.);
 a.xy=rot(heading)*a.xy;N.xy=rot(heading)*N.xy;
 p=origin.xyz+origin.w*a;gl_Position=vp*vec4(p,1.);
}"""
FS = """#version 330
in vec3 p,N,C;out vec4 frag;
uniform sampler2D tex;uniform sampler2DShadow shadow;
uniform vec3 eye;uniform mat4 light;uniform int mode;uniform float t,focus;
float n(vec2 a){return texture(tex,a).r;}
void main(){
 vec3 v=normalize(eye-p),l=normalize(vec3(-.58,.44,.78)),u=normalize(N);
 vec3 c=C;float grain=n(p.xy*1.86+p.z*.6)-.5;
 float g=n(p.xy*.086)-.5;
 if(mode==7){
 vec2 q=p.xy;
 vec2 r=vec2(n(q*vec2(.027,.055)+t*.004),n(q*.021-t*.003))-.5;
 vec2 rip=vec2(n(q*vec2(.12,.21)-t*.013),n(q*.19+t*.016))-.5;
 u=normalize(vec3(.31*r+.145*rip+.035*sin(74.*q+5.*t+r),1.));
 vec3 refl=reflect(-v,u);
 c=mix(vec3(.095,.196,.217),vec3(.83,.7,.47),pow(1.-max(0.,dot(u,v)),2.8));
 c+=.13*r.y+.07*rip.x+.66*pow(max(0.,dot(refl,normalize(vec3(.73,.22,.51)))),92.);
 c+=.13*smoothstep(.52,.8,n(q*.007+refl.xy*.079));
 }else if(mode==6){
 float path=abs(p.x)+g*.23;
 float moss=smoothstep(.25,.61,path)*smoothstep(.02,.31,p.z);
 c=mix(vec3(.46,.33,.215),mix(vec3(.24,.31,.126),vec3(.49,.46,.21),n(p.xy*.011)),moss);
 c+=grain*.18+.20*g+.18*(n(p.xy*.44)-.5);
 u=normalize(u+vec3(grain,.42*g,0.)*.54);
 }else c*=1.+grain*.23+g*.1;
 vec3 sc=(light*vec4(p,1.)).xyz*.5+.5;
 float vis=texture(shadow,vec3(sc.xy,sc.z-.00063));
 if(max(abs(sc.x-.5),abs(sc.y-.5))>.495)vis=1.;
 vec3 sun=vec3(1.22,1.,.73);
 vec3 rgb=c*(vec3(.51,.59,.69)*(.8+.2*u.z)+vis*sun*max(0.,dot(l,u)));
 rgb+=.11*sun*pow(1.-abs(dot(v,u)),4.)*vis;
 if(mode==1||mode==2)rgb+=.17*sun*vis*pow(max(0.,dot(u,normalize(v+l))),20.);
 float d=1./gl_FragCoord.w;
 float mist=1.-exp(-.064*max(0.,d-.59*focus));
 rgb=mix(rgb,vec3(.89,.81,.68),mist);
 frag=vec4(rgb,1.);
}"""


def elevation(x, y):
    b = (
        abs(y - 0.65 * np.sin(0.52 * x) * np.minimum(1, x * x * 0.24))
        - 2.13
        + 0.087 * np.sin(1.8 * x)
    )
    return 0.32 * np.clip(b * 2.15, -1, 1) + np.clip(b, 0, 1) * np.clip(
        (abs(x) - 0.7) * 0.57, 0, 1
    ) * (
        0.14
        + 0.1 * np.sin(x * 2 + y)
        + 1.29 * np.exp(-((x - 4.6) ** 2 + (y + 4.1) ** 2) / 6)
        + 1.18 * np.exp(-((x + 4) ** 2 + (y - 5) ** 2) / 4)
        + np.maximum(0, np.hypot(x, y) - 7)
        * (0.23 + 0.13 * np.cos(0.6 * y) * np.sin(0.63 * x))
    )


def spot(x, y, s=1):
    return x, y, max(0.32 if abs(x) < 0.34 else 0, elevation(x, y)), s


wood = (120, 76, 45)
iron = (131, 139, 141)
hide = (53, 37, 31)
red = (177, 35, 25)
blue = (26, 78, 110)
ivory = (237, 214, 165)
gold = (209, 151, 60)


def models():
    rng = np.random.default_rng(1297)
    models = {}
    parts = []

    def add(points, normals, color):
        p = np.asarray(points).reshape(-1, 3)
        parts.append(
            np.column_stack(
                [
                    p,
                    np.broadcast_to(normals, p.shape),
                    np.broadcast_to(np.asarray(color) / 255, p.shape),
                ]
            )
        )

    def save(name, mode):
        models[name] = (np.vstack(parts).astype("f"), mode)
        parts.clear()

    def box(at, d, col):
        for i in range(3):
            for side in [-1, 1]:
                x = np.roll(
                    [[side, -1, -1], [side, 1, -1], [side, 1, 1], [side, -1, 1]], i, 1
                )
                add(
                    (at + x * np.array(d) * 0.5)[[0, 1, 2, 0, 2, 3]],
                    np.roll([side, 0, 0], i),
                    col,
                )

    def ball(at, r, col, n=8):
        v, u = np.mgrid[-pi / 2 : pi / 2 : 6j, 0 : 2 * pi : complex(n + 1)]
        a = np.stack([np.cos(v) * np.cos(u), np.cos(v) * np.sin(u), np.sin(v)], 2)
        ids = np.arange(u.size).reshape(u.shape)[:-1, :-1].flatten()
        z = a.reshape(-1, 3)[ids[:, None] + [0, 1, n + 2, 0, n + 2, n + 1]].reshape(
            -1, 3
        )
        add(at + z * r, z / r, col)

    def rod(a, b, r, col, s=None, n=7):
        axis = np.subtract(b, a)
        axis = axis / np.linalg.norm(axis)
        u = np.cross(axis, [0, 0, 1] if abs(axis[2]) < 0.95 else [0, 1, 0])
        u /= np.linalg.norm(u)
        v = np.cross(axis, u)
        m = np.arange(n + 1)[:, None] * 2 * pi / n
        w = u * np.cos(m) + v * np.sin(m)
        P = a + w * r
        Q = b + w * (r if s is None else s)
        add(
            np.stack([P[:-1], Q[:-1], Q[1:], P[:-1], P[1:], Q[1:]], 1),
            np.stack([w[:-1], w[:-1], w[1:], w[:-1], w[1:], w[1:]], 1).reshape(-1, 3),
            col,
        )
        for p, h, nrm in [(P, a, -axis), (Q, b, axis)]:
            add(
                np.stack([p[:-1], p[1:], np.broadcast_to(h, p[:-1].shape)], 1), nrm, col
            )

    def crest(x, y, z):
        box((x, y, z), (0.011, 0.006, 0.103), ivory)
        box((x, y, z + 0.018), (0.089, 0.006, 0.011), ivory)

    for name, col in [("red", red), ("blue", blue), ("horse", red)]:
        horse = name == "horse"
        z = 0.284 if horse else 0.124
        if horse:
            coat = (151, 69, 36)
            ball((0, 0, 0.211), (0.069, 0.16, 0.075), coat, 12)
            rod((0, -0.081, 0.21), (0, -0.168, 0.341), 0.061, coat, 0.032, 12)
            rod((0, -0.063, 0.259), (0, -0.149, 0.365), 0.018, hide, 0.011)
            ball((0, -0.185, 0.341), (0.04, 0.057, 0.039), coat)
            rod((0, -0.19, 0.34), (0, -0.25, 0.284), 0.034, coat, 0.022)
            rod((0, -0.206, 0.369), (0, -0.267, 0.298), 0.007, ivory, 0.003)
            ball((0, -0.25, 0.283), (0.023, 0.019, 0.016), hide)
            rod((0, 0.126, 0.23), (0, 0.213, 0.092), 0.023, hide, 0.012)
            for s in [-1, 1]:
                rod(
                    (0.021 * s, -0.166, 0.36),
                    (0.025 * s, -0.164, 0.408),
                    0.012,
                    coat,
                    0.001,
                )
                ball((0.037 * s, -0.194, 0.348), (0.005, 0.006, 0.006), hide)
                rod((s * 0.036, -0.2, 0.325), (s * 0.041, -0.052, 0.346), 0.003, hide)
                for k in [-1, 1]:
                    x = s * 0.038
                    y = k * 0.098
                    rod((x, y, 0.226), (x, y + 0.015 * k, 0.109), 0.031, coat, 0.014)
                    rod((x, y + 0.015 * k, 0.117), (x, y, 0.018), 0.014, coat, 0.008)
                    rod((x, y, 0.052), (x, y, 0.018), 0.011, ivory)
                    rod((x, y, 0.021), (x, y - 0.005, 0.004), 0.014, hide, 0.017)
            box((0, 0.01, 0.236), (0.148, 0.14, 0.09), gold)
            box((0, 0.01, 0.242), (0.151, 0.13, 0.084), red)
        for s in [-1, 1]:
            x = s * (0.078 if horse else 0.023)
            rod((s * 0.018, 0, z + 0.02), (x, -0.02, z - 0.039), 0.021, iron, 0.015)
            rod((x, -0.02, z - 0.039), (x, 0, z - 0.11), 0.015, hide, 0.012)
            ball((x, -0.012, z - 0.111), (0.014, 0.024, 0.012), hide, 6)
            rod(
                (s * 0.038, 0, z + 0.093),
                (s * 0.059, -0.013, z + 0.05),
                0.018,
                col,
                0.015,
            )
            rod(
                (s * 0.059, -0.013, z + 0.05),
                (s * 0.064, -0.055, z + 0.058),
                0.014,
                iron,
                0.01,
            )
        rod((0, 0, z), (0, 0, z + 0.103), 0.041, col, 0.047, 10)
        rod((0, 0, z + 0.022), (0, 0, z + 0.033), 0.044, hide)
        ball((0, -0.004, z + 0.124), (0.028, 0.028, 0.035), (156, 99, 63))
        ball((0, -0.014, z + 0.113), (0.024, 0.019, 0.016), hide)
        ball((0, 0, z + 0.15), (0.035, 0.037, 0.029), iron)
        rod((0, 0, z + 0.137), (0, 0, z + 0.145), 0.042, iron, 0.035, 12)
        box((0, -0.031, z + 0.134), (0.036, 0.007, 0.007), hide)
        box((0, -0.036, z + 0.13), (0.006, 0.006, 0.025), iron)
        if col == red:
            crest(0, 0.048, z + 0.059)
        if not horse:
            rod((-0.092, -0.05, 0), (-0.092, -0.05, 0.5), 0.005, wood, 0.004, 5)
            rod((-0.092, -0.05, 0.5), (-0.092, -0.05, 0.56), 0.01, iron, 0)
            rod((-0.061, -0.05, 0.18), (-0.092, -0.05, 0.18), 0.009, hide)
            rod((0.041, -0.059, 0.17), (0.041, -0.078, 0.17), 0.066, hide, 0.065, 12)
            rod((0.041, -0.078, 0.17), (0.041, -0.08, 0.17), 0.059, col, n=12)
            if col == red:
                crest(0.041, -0.083, 0.17)
        save(name, 2 if horse else 1)
    for key, col in [("standard", blue), ("pennant", red)]:
        rod((0, 0, 0), (0, 0, 0.86), 0.007, wood)
        for x in np.arange(0.01, 0.48, 0.02):
            box((x, 0, 0.691), (0.0201, 0.003, 0.208), col)
            box((x, 0, 0.797), (0.0201, 0.004, 0.009), gold)
        save(key, 3)
    for y in np.arange(-2.57, 2.59, 0.071):
        box(
            (0, y, 0.303),
            (0.695, 0.069, 0.034),
            np.array([161, 110, 67]) * rng.uniform(0.75, 1.13),
        )
    for x in [-0.32, 0.32]:
        for z, r in [(0.25, 0.036), (0.446, 0.012), (0.53, 0.016)]:
            rod((x, -2.57, z), (x, 2.57, z), r, wood)
        for y in np.arange(-2.52, 2.55, 0.56):
            rod((x, y, -0.07), (x, y, 0.56), 0.033, wood, 0.019)
            rod((x, y, 0.505), (x, y, 0.522), 0.022, hide)
            rod((x, y, 0), (-x, y, 0.226), 0.021, wood)
            box((0, y, 0.22), (0.718, 0.05, 0.059), wood)
    save("span", 0)
    box((0, 0, 0.32), (1.26, 1.26, 1.17), (117, 114, 102))
    for x in [-0.62, 0.62]:
        for y in [-0.62, 0.62]:
            rod((x, y, -0.47), (x, y, 1.12), 0.27, (136, 130, 114), n=12)
            for i in range(10):
                box(
                    (x + 0.23 * cos(i * pi / 5), y + 0.23 * sin(i * pi / 5), 1.17),
                    (0.116, 0.116, 0.118),
                    (128, 120, 104),
                )
            for j in [-1, 1]:
                box((x, y + 0.268 * j, 0.74), (0.048, 0.025, 0.157), hide)
    save("castle", 0)
    for i, tone in enumerate(
        [(78, 99, 45), (171, 92, 26), (135, 116, 31), (51, 78, 38)]
    ):
        rod((0, 0, -0.19), (0, 0, 0.84), 0.055, wood, 0.023)
        for j in range(19):
            u, v = 0.31 * cos(j * 2.4), 0.31 * sin(j * 2.4)
            z = 0.49 + j * 0.036
            center = np.array([u, v, z])
            rod((0, 0, z * 0.54), center, 0.023, wood, 0.006, 4)
            for a in range(14):
                q = center + rng.normal(0, 0.091, 3)
                add(
                    q + rng.uniform(-0.154, 0.154, (3, 3)),
                    (u, v, rng.uniform(0.05, 0.53)),
                    np.array(tone) * rng.uniform(0.68, 1.31),
                )
        save("oak" + str(i), 4)
    rod((0, 0, -0.01), (0, 0, 0.013), 0.14, wood, n=24)
    rod((0, 0, 0.013), (0, 0, 0.019), 0.132, red, n=24)
    box((0, 0, 0.02), (0.026, 0.254, 0.004), ivory)
    box((0, 0.026, 0.02), (0.24, 0.024, 0.004), ivory)
    ball((0, 0.026, 0.023), (0.025, 0.025, 0.013), iron)
    save("lost", 5)
    x = np.r_[-39:-9:0.63, -9:9:0.14, 9:40:0.63]
    X, Y = np.meshgrid(x, x)
    Z = elevation(X, Y)
    dy, dx = np.gradient(Z, x, x)
    a = np.stack((X, Y, Z, -dx, -dy, 1 + 0 * X, X * 0, X * 0, X * 0), 2)
    ids = np.arange(X.size).reshape(X.shape)[:-1, :-1].ravel()
    models["field"] = (
        a.reshape(-1, 9)[
            ids[:, None] + [0, 1, len(x) + 1, 0, len(x) + 1, len(x)]
        ].astype("f"),
        6,
    )
    box((0, 0, -0.05), (80, 80, 0.1), wood)
    save("water", 7)
    return models


class World:
    def __init__(self, w, h):
        self.w, self.h = w, h
        ctx = self.ctx = gl.create_standalone_context(backend="egl")
        ctx.enable(gl.DEPTH_TEST)
        self.fb = ctx.simple_framebuffer((w, h))
        depth = ctx.depth_texture((1536, 1536))
        depth.repeat_x = depth.repeat_y = False
        self.shadow = ctx.framebuffer(depth_attachment=depth)
        rng = np.random.default_rng(1297)
        self.tex = ctx.texture(
            (1024, 1024), 1, rng.integers(0, 256, (1024, 1024), dtype="u1").tobytes()
        )
        self.tex.build_mipmaps()
        self.prog = ctx.program(vertex_shader=VS, fragment_shader=FS)
        self.sun = ctx.program(
            vertex_shader=VS, fragment_shader="#version 330\nvoid main(){}"
        )
        light = np.array(
            M.orthogonal_projection(-9, 9, -9, 9, 0.1, 35)
            * M.look_at([-9, 6.8, 12], [0, 0, 0], [0, 0, 1]),
            "f",
        )
        self.prog["light"].write(light)
        self.sun["vp"].write(light)
        self.prog["shadow"] = 0
        self.prog["tex"] = 1
        self.data = {}
        for key, (mesh, k) in models().items():
            v = ctx.buffer(mesh)
            buf = ctx.buffer(reserve=16 * 256)

            def array(program, attrs):
                return ctx.vertex_array(program, [(v, *attrs), (buf, "4f/i", "origin")])

            self.data[key] = (
                buf,
                k,
                array(self.prog, ("3f 3f 3f", "position", "normal", "color")),
                array(self.sun, ("3f 24x", "position")),
            )
        self.trees = [[] for _ in range(4)]
        for i in range(370):
            x, y = rng.uniform(-13, 13, 2)
            if (
                abs(x) > 1.65
                and elevation(x, y) > 0.25
                and not (0 < x < 7 and -6.5 < y < -2)
                and not (-6 < x < -2 and 2 < y < 7)
                and not (-3 < x < 0 and -5.5 < y < -2)
            ):
                self.trees[i % 4].append(spot(x, y, rng.uniform(0.6, 1.43)))

    def render(self, shot, u, t):
        u = 0.72 * u + 0.28 * u * u * (3 - 2 * u)
        batches = []

        def place(name, spots=((0, 0, 0, 1),), heading=0, pace=0, tilt=0):
            if len(spots):
                batches.append((name, np.asarray(spots, "f"), heading, pace, tilt))

        def line(x, y, w, h, dx=0.175, dy=0.24):
            return [
                spot(
                    x + (i - (w - 1) / 2) * dx + 0.008 * sin(i + k),
                    y + dy * k + 0.009 * cos(2 * i + k),
                    1 + 0.049 * sin(i * 42 + k * 7),
                )
                for k in range(h)
                for i in range(w)
            ]

        for name in ("field", "water", "span"):
            place(name)
        for i, trees in enumerate(self.trees):
            place("oak" + str(i), trees)
        place("castle", [(-4, 5, 1.21, 1.18)])
        place("pennant", [(-4.71, 5.71, 2.54, 1.25)])
        hy = {
            "valley": 4.23 - 1.56 * u,
            "cavalry": 6.75 - 2.12 * u,
            "riders": 1.5 - 2.78 * u,
            "retreat": 3.1 + 2.85 * u,
        }.get(shot)
        if hy is not None:
            back = shot == "retreat"
            place(
                "horse",
                line(0, hy, 2, 4, 0.26, -0.65 if back else 0.65),
                pi if back else 0,
                0.54 if shot == "valley" else 1,
            )
        sy = {
            "valley": 4.23 - 1.56 * u + 2.7,
            "march": 4.2 - 1.92 * u,
            "river": 2.6,
            "crossing": -2.6 - 1.7 * u,
            "blocked": 1.3,
            "watch": 2.83,
            "ridge": 3.22,
            "timber": 3.6,
            "charge": -3.45,
        }.get(shot)
        if sy is not None:
            place(
                "red",
                line(0, sy, 3, 28),
                0,
                1 if shot in ("crossing", "march", "valley") else 0,
            )
            if shot in ("march", "crossing", "river"):
                place("pennant", [spot(0.13, sy + 0.08)])
        if shot in ("trap", "blocked"):
            place("red", line(-0.92, -3.02, 9, 6, 0.18, -0.221))
        sx = 3.98
        z = -3.86
        if shot in ("ridge", "watch"):
            place(
                "blue",
                [spot(3.51, -3.72, 1.08), spot(3.52, -4.04, 1.03)]
                + line(3.52, -4.48, 1, 5, 0.18, -0.22),
                -2.32,
                0,
                0.14 + 1.13 * u if shot == "watch" else 0.1,
            )
        if shot in ("wait", "spears", "charge", "valley", "river"):
            if shot == "charge":
                sx -= 2.55 * u
            tilt = {"charge": 1.23, "spears": 1.26 * np.clip((u - 0.76) * 6, 0, 1)}.get(
                shot, 0
            )
            place(
                "blue",
                line(sx + 0.45, z + 0.9, 5, 10, 0.238, -0.194),
                -pi / 2,
                1.22 if shot == "charge" else 0,
                tilt,
            )
            place("standard", [spot(sx + 0.28, z + 0.32, 1.15)])
        if shot in ("trap", "blocked", "banner", "bridge"):
            a = 1.5 - 1.48 * min(1, u * 1.65) if shot == "trap" else 0.02
            place("blue", line(a, -2.67, 9, 2, 0.17, -0.18), pi, 0.1)
            place(
                "blue",
                line(a + 1.2, -3.2, 3, 9, 0.21, -0.21),
                -pi / 2,
                0.9 if shot == "trap" else 0,
                0.76,
            )
            if shot == "banner":
                place("standard", [spot(0.14, -2.95, 1.14)])
        if shot == "shield":
            place(
                "lost",
                [(-0.68 - 0.79 * u, 0.12, 0.016 + 0.009 * sin(6 * t), 1)],
                0.56 * t,
            )
        high = elevation(sx, z) + 0.19
        cams = {
            "valley": (0, 1.8 - 2 * u, 0.24, 14 - 4 * u, 145 + 15 * u, 48 - 12 * u, 46),
            "keep": (-4, 5, 1.98, 6.6 - u, -34 + 29 * u, 16 - 8 * u, 48),
            "cavalry": (
                0,
                (hy or 0) + 0.04,
                0.59,
                1.69 - 0.31 * u,
                36 - 22 * u,
                8 - 4 * u,
                42,
            ),
            "march": (
                0,
                (sy or 0) + 0.5,
                0.55,
                1.61 + 2 * u,
                150 + 23 * u,
                9 + 24 * u,
                44,
            ),
            "ridge": (3.46, -3.86, 1.6, 1.45 + u, 37 + 10 * u, 12 + 8 * u, 45),
            "watch": (3.44, -3.77, 1.58, 1 + 0.65 * u, 62 - 21 * u, 11, 44),
            "river": (1.6, -0.43, 0.25, 13.6 - u, 4 - 6 * u, 67 + 16 * u, 53),
            "timber": (-0.24, 0.3 - 1.6 * u, 0.2, 1.61, -51 + 19 * u, 3, 44),
            "riders": (
                0,
                (hy or 0) + 0.04,
                0.58,
                1.47 + 0.14 * u,
                4 - 8 * u,
                8 + 11 * u,
                43,
            ),
            "wait": (sx, z, high, 1.82 - 0.59 * u, -53 - 21 * u, 9, 44),
            "crossing": (
                0,
                -1.3 + 2.53 * u,
                0.51,
                5.3 + u,
                -42 - 26 * u,
                24 + 13 * u,
                42,
            ),
            "spears": (
                sx,
                z + 0.29,
                high + 0.038,
                1.19 - 0.25 * u,
                -106 - 24 * u,
                9,
                37,
            ),
            "charge": (sx, z, high, 1.64 + 0.7 * u, -46 + 24 * u, 10 + 5 * u, 44),
            "trap": (0, -3.19, 0.46, 7.8 + 0.79 * u, -112 + 22 * u, 47 + 31 * u, 48),
            "blocked": (0, 0.96 - 1.1 * u, 0.51, 3.75, 177 + 6 * u, 16, 42),
            "shield": (
                -0.68 - 0.79 * u,
                0.12,
                0.034,
                1.09 + 0.34 * u,
                -119 + 23 * u,
                39 - 15 * u,
                39,
            ),
            "retreat": (
                0,
                (hy or 0) - 0.55,
                0.57,
                2.31 + 1.68 * u,
                -13 + 21 * u,
                12,
                42,
            ),
            "banner": (0.29, -2.97, 0.78, 2.2 + 0.54 * u, 30 + 35 * u, 10 + 15 * u, 43),
            "bridge": (0, -0.32, 0.23, 10 + u, -13 + 12 * u, 76 + 10 * u, 44),
            "sunset": (0, 0, 0.22, 10.6 + 2 * u, 154 + 9 * u, 37, 43),
        }
        x, y, h, d, az, el, fov = cams[shot]
        az, el = radians(az), radians(el)
        target = np.array([x, y, h])
        eye = target + d * np.array([sin(az) * cos(el), -cos(az) * cos(el), sin(el)])
        matrix = M.perspective_projection(fov, self.w / self.h, 0.023, 70) * M.look_at(
            eye, target, [0, 0, 1]
        )
        self.prog["vp"].write(np.array(matrix, "f"))
        self.prog["eye"].value = tuple(eye)
        self.prog["focus"].value = d
        for shadow, prog, fb in [
            (True, self.sun, self.shadow),
            (False, self.prog, self.fb),
        ]:
            fb.use()
            fb.clear(0.86, 0.8, 0.7)
            prog["t"].value = t
            if not shadow:
                self.shadow.depth_attachment.use(0)
                self.tex.use(1)
            for key, instances, yaw, pace, tilt in batches:
                buf, k, main, depth = self.data[key]
                if shadow and k >= 6:
                    continue
                buf.write(instances)
                prog["heading"].value = yaw
                prog["mode"].value = k
                prog["pace"].value = pace
                prog["tilt"].value = float(tilt)
                (depth if shadow else main).render(instances=len(instances))
        return (
            np.frombuffer(self.fb.read(components=3, alignment=1), np.uint8)
            .reshape(self.h, self.w, 3)[::-1]
            .copy()
        )
