package dev.abhilab.jarvis;

import android.content.Context;
import android.graphics.*;
import android.view.View;

/** Static, low-cost version of the HUD for Android's local chat interface. */
final class LocalDial extends View {
    private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path curve = new Path();
    private final RadialGradient glow = new RadialGradient(0,0,118,
            new int[]{0xff015bd1,0xff0a4584,0xff0b2240,0x00031020},
            new float[]{0,.38f,.75f,1}, Shader.TileMode.CLAMP);

    LocalDial(Context c) { super(c); setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO); }

    @Override protected void onDraw(Canvas c) {
        float scale = Math.min(getWidth(),getHeight()) / 236f;
        c.save();
        c.translate(getWidth()/2f,getHeight()/2f);
        c.scale(scale,scale);
        brush.setStyle(Paint.Style.FILL);
        brush.setShader(glow);
        c.drawCircle(0,0,118,brush);
        brush.setShader(null);
        brush.setStyle(Paint.Style.STROKE);
        for (int i=0;i<144;i++) {
            brush.setColor(i%12==0 ? 0xff8eeaff : 0x8831a4df);
            brush.setStrokeWidth(i%12==0 ? 1.4f : .6f);
            c.drawLine(0,93,0,i%12==0 ? 100 : 96,brush);
            c.rotate(2.5f);
        }
        brush.setStrokeWidth(.7f);
        brush.setColor(0x7750bdff);
        c.drawCircle(0,0,86,brush);
        c.drawCircle(0,0,106,brush);
        brush.setColor(0xcc7decff);
        brush.setStrokeWidth(2f);
        for (int i=0;i<4;i++) c.drawArc(-89,-89,89,89,i*90+10,52,false,brush);
        brush.setStrokeWidth(.8f);
        for (int k=0;k<32;k++) {
            curve.reset();
            brush.setColor(k%9==0 ? 0xff83f0ff : k<16 ? 0x89289fff : 0x715cefff);
            for (int j=0;j<=160;j++) {
                double t=j*Math.PI/80;
                double r=57 + 11*Math.sin(3*t+k*.12) + 6*Math.cos(5*t-k*.06) + 3*Math.sin(7*t);
                float x=(float)(r*Math.cos(t)), y=(float)(r*Math.sin(t));
                if (j==0) curve.moveTo(x,y); else curve.lineTo(x,y);
            }
            c.drawPath(curve,brush);
        }
        c.restore();
    }
}
