#include <math.h>
#include <stdint.h>

/* Orthographic triangle rasterizer. Camera depth increases toward the eye. */
void draw(int width, int height, uint8_t *rgb, float *depth, int count,
          const float *vertices, const float *normals, const float *pose,
          const float *color, float scale) {
    for (int i=0; i<count; ++i) {
        float x[3], y[3], z[3];
        for (int j=0; j<3; ++j) {
            const float *v=vertices+9*i+3*j;
            float p[3];
            for(int k=0;k<3;++k) {
                const float *r=pose+4*k;
                p[k]=r[0]*v[0]+r[1]*v[1]+r[2]*v[2]+r[3];
            }
            x[j]=width*0.5f+scale*p[0];
            y[j]=height*0.5f-scale*p[1];
            z[j]=p[2];
        }
        float den=(y[1]-y[2])*(x[0]-x[2])+(x[2]-x[1])*(y[0]-y[2]);
        if(fabsf(den)<1e-6f) continue;
        int x0=fmaxf(0,floorf(fminf(x[0],fminf(x[1],x[2]))));
        int x1=fminf(width-1,ceilf(fmaxf(x[0],fmaxf(x[1],x[2]))));
        int y0=fmaxf(0,floorf(fminf(y[0],fminf(y[1],y[2]))));
        int y1=fminf(height-1,ceilf(fmaxf(y[0],fmaxf(y[1],y[2]))));
        const float *n=normals+3*i;
        float light=0;
        for(int k=0;k<3;++k)
            light+=n[k]*(-0.35f*pose[k]+0.55f*pose[4+k]+0.75f*pose[8+k]);
        float shade=.55f+.43f*fmaxf(0,light);
        for(int b=y0;b<=y1;++b) for(int a=x0;a<=x1;++a) {
            float u=((y[1]-y[2])*(a+.5f-x[2])+(x[2]-x[1])*(b+.5f-y[2]))/den;
            float v=((y[2]-y[0])*(a+.5f-x[2])+(x[0]-x[2])*(b+.5f-y[2]))/den;
            if(u<0 || v<0 || u+v>1) continue;
            float d=u*z[0]+v*z[1]+(1-u-v)*z[2];
            int pixel=b*width+a;
            if(d<=depth[pixel]) continue;
            depth[pixel]=d;
            for(int k=0;k<3;++k) rgb[pixel*3+k]=(uint8_t)(color[k]*shade);
        }
    }
}
