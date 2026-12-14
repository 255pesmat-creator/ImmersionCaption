"""Offline Japanese hint replay. No audio, GPU, network or user profile writes."""
import sys
import statistics
from pathlib import Path
from time import perf_counter

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.immersion.languages import MODULES

CASES = [
    ("明日の朝、電車に乗る。","I'll take the train tomorrow morning."),
    ("電車を降りる。","I get off the train."),
    ("いつも薬を飲む。","I always take medicine."),
    ("水を飲む。","I drink water."),
    ("予約を取る。","I'll make a reservation."),
    ("窓を閉める。","Close the window."),
    ("電気を消す。","Turn off the lights."),
    ("電気をつける。","Turn on the light."),
    ("靴を脱ぐ。","Take off your shoes."),
    ("傘を差す。","I put up my umbrella."),
    ("写真を撮る。","I take a photo."),
    ("気をつける。","Be careful."),
    ("時間がかかる。","It takes time."),
    ("お腹が空く。","I get hungry."),
    ("約束を守る。","I keep my promise."),
    ("席を立つ。","I get up from my seat."),
    ("お風呂に入る。","I'll take a bath."),
    ("電話に出る。","I answer the phone."),
    ("朝ご飯を食べる。","I eat breakfast."),
    ("昨日は友達と映画を見ました。","I watched a movie with a friend yesterday."),
    ("コーヒーを注文しました。","I ordered coffee."),
    ("仕事をしています。","I'm working."),
    ("本当にそう思います。","I really think so."),
    ("今日は雨です。","It's raining today."),
    ("駅から駅まで歩く。","Walk from station to station."),
    ("新幹線の切符を買う。","Buy a bullet train ticket."),
    ("交差点で右に曲がる。","Turn right at the intersection."),
    ("銀行でお金を下ろす。","I withdraw money at the bank."),
    ("部屋に入る。","Enter the room."),
    ("気にしないでください。","Don't worry about it."),
]

def replay():
    module = MODULES["ja"]
    times = []
    for iteration in range(16):
        for text, english in CASES:
            begin = perf_counter()
            entries = module.analyze(text)
            line = module.render(text, entries, 50, 0, english, {}, 1)
            if iteration:
                times.append((perf_counter()-begin)*1000)
            else:
                print(text, line, module.render(text, entries, 100, 0, english, {}, 1), sep=" | ")
    print(f"{len(times)} warm samples, median {statistics.median(times):.3f} ms, p95 {statistics.quantiles(times,n=20)[18]:.3f} ms")

if __name__ == "__main__":
    replay()
