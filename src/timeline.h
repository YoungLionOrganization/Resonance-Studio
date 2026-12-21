#pragma once
#include <QtGlobal>

struct Timeline {
    int duration=1;
    int left=0;
    int right=1;
    int bpm=0;

    int position(double x, int width) const {
        const auto ms=left+qBound(0,qRound(x*(right-left)/qMax(1,width)),right-left);
        if (bpm<=0 || ms==0 || ms==duration) return ms;
        const auto beat=qRound64(double(ms)*bpm/60000);
        return qBound(left,qRound(beat*60000.0/bpm),right);
    }

    void zoom(int a, int b) {
        if (a<0 || a>=b || b>duration) return;
        left=a;
        right=b;
    }
};
