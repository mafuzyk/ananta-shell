#version 440
// qsb --qt6 -o color-preview.frag.qsb color-preview.frag
// Same transfer function as display_gamma.c, sampled for local feedback only.
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float exponent;
    float warmth;
    float strength;
};
layout(binding=1) uniform sampler2D source;
void main() {
    vec4 p = texture(source, qt_TexCoord0);
    vec3 value = p.rgb / max(p.a, 0.0001);
    float g = (99.47080 * log(warmth) - 161.11957) / (99.47080 * log(65.0) - 161.11957);
    float b = (138.51773 * log(warmth - 10.0) - 305.04479) / (138.51773 * log(55.0) - 305.04479);
    vec3 gain = clamp(vec3(1.0, g, b), 0.0, 1.0) * strength;
    fragColor = vec4(pow(max(value,vec3(0.0)), vec3(exponent)) * gain * p.a, p.a) * qt_Opacity;
}
