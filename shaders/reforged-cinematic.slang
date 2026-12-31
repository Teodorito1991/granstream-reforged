#version 450

// Reforged Cinematic: original adaptive-sharpen + warm filmic contrast shader for Beetle PSX HW
layout(push_constant) uniform Push {
    vec4 SourceSize;
    vec4 OriginalSize;
    vec4 OutputSize;
    uint FrameCount;
} params;

layout(std140, set = 0, binding = 0) uniform UBO {
    mat4 MVP;
} global;

#pragma stage vertex
layout(location = 0) in vec4 Position;
layout(location = 1) in vec2 TexCoord;
layout(location = 0) out vec2 vTexCoord;

void main() {
    gl_Position = global.MVP * Position;
    vTexCoord = TexCoord;
}

#pragma stage fragment
layout(location = 0) in vec2 vTexCoord;
layout(location = 0) out vec4 FragColor;
layout(set = 0, binding = 2) uniform sampler2D Source;

void main() {
    vec2 px = params.SourceSize.zw;
    vec3 c  = texture(Source, vTexCoord).rgb;
    vec3 n  = texture(Source, vTexCoord + vec2(0.0, -px.y)).rgb;
    vec3 s  = texture(Source, vTexCoord + vec2(0.0,  px.y)).rgb;
    vec3 e  = texture(Source, vTexCoord + vec2( px.x, 0.0)).rgb;
    vec3 w  = texture(Source, vTexCoord + vec2(-px.x, 0.0)).rgb;

    // Subtle unsharp detail lift without ringing
    vec3 blur = 0.25 * (n + s + e + w);
    vec3 sharp = clamp(c + (c - blur) * 0.42, 0.0, 1.0);

    // Gentle filmic contrast + slight saturation clarity
    vec3 graded = clamp((sharp - 0.5) * 1.06 + 0.5, 0.0, 1.0);
    float luma = dot(graded, vec3(0.299, 0.587, 0.114));
    graded = clamp(mix(vec3(luma), graded, 1.08), 0.0, 1.0);

    // Soft edge vignette
    vec2 uv = vTexCoord * 2.0 - 1.0;
    float vig = 1.0 - dot(uv, uv) * 0.06;
    FragColor = vec4(graded * vig, 1.0);
}
