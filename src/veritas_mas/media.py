"""Optional, bounded local observations; no user-supplied paths or remote inputs."""
import base64
import io


def inspect(media, name, start_sec=0, end_sec=None, num_frames=3, crop_face=False):
    end = end_sec if end_sec is not None else start_sec + 12
    if not 0 < end-start_sec <= 30 or num_frames < 1:
        return {"error":"INVALID_WINDOW"}
    try:
        import av
        import numpy as np
        video = name == "inspect_video_frames"
        if video:
            import cv2
        with av.open(io.BytesIO(media), options={"protocol_whitelist":"pipe"}) as container:
            stream = (container.streams.video if video else container.streams.audio)[0]
            if start_sec:
                container.seek(int(start_sec * av.time_base))
            pieces = []
            times = np.linspace(start_sec, end, num_frames, endpoint=False)
            sampler = av.AudioResampler(format="flt", layout="mono", rate=8000) if not video else None
            if video and crop_face:
                cascade = cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
            for i, frame in enumerate(container.decode(stream)):
                if i > 5000 or frame.time is None or frame.time >= end:
                    break
                if frame.time < start_sec:
                    continue
                if not video:
                    pieces.extend(s.to_ndarray().ravel() for s in sampler.resample(frame))
                    continue
                if frame.time < times[len(pieces)]:
                    continue
                img = frame.to_ndarray(format="bgr24")
                cropped = False
                if crop_face:
                    boxes = cascade.detectMultiScale(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 1.1, 5)
                    if len(boxes)==1:
                        x,y,w,h = boxes[0]
                        img, cropped = img[y:y+h,x:x+w], True
                ratio = min(1, 448/max(img.shape[:2]))
                img = cv2.resize(img,None,fx=ratio,fy=ratio)
                ok, buf = cv2.imencode(".jpg",img,[cv2.IMWRITE_JPEG_QUALITY,80])
                if ok:
                    pieces.append(dict(seconds=round(frame.time,3), cropped=cropped,
                                       jpeg=base64.b64encode(buf).decode()))
                if len(pieces)==num_frames:
                    break
            if not pieces:
                return {"error":"NO_SAMPLES"}
            if video:
                return {"frames":pieces}
            data = np.concatenate(pieces)[:240000]
            frames = data[:len(data)//320*320].reshape(-1,320)
            if not len(frames):
                return {"error":"NO_SAMPLES"}
            rms = np.sqrt(np.mean(frames**2,axis=1))
            active = rms > max(0.005, np.percentile(rms,90)*0.15)
            pauses = sum(len(x)>=5 for x in "".join(map(str,active.astype(int))).strip("0").split("1"))
            pitch = []
            for f in frames[active]:
                corr = np.correlate(f-f.mean(),f-f.mean(),"full")[319:]
                lag = 20+int(corr[20:115].argmax())
                if corr[lag]>0.4*corr[0]:
                    pitch.append(8000/lag)
            return dict(pause_count=pauses, active_ratio=round(float(active.mean()),3),
                        pitch_hz=round(float(np.median(pitch)),1) if pitch else None,
                        rms_std=round(float(rms.std()),5))
    except ImportError:
        return {"error":"MEDIA_UNAVAILABLE","hint":"Install the media extra / 请安装 media 扩展"}
    except Exception:
        return {"error":"MEDIA_UNREADABLE","hint":"No matching stream or unsupported file / 无对应轨道或无法解码"}
