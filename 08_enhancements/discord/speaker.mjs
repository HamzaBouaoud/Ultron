import { AudioPlayerStatus, createAudioPlayer, createAudioResource, NoSubscriberBehavior, StreamType } from "@discordjs/voice";

/** Plays one answer at a time. */
export class Speaker {
  player = createAudioPlayer({ behaviors: { noSubscriber: NoSubscriberBehavior.Play, maxMissedFrames: 250 } });

  constructor() { this.player.on("error", () => console.log("The voice stopped early.")); }

  play(stream) {
    return new Promise((done) => {
      this.done?.();
      this.done = done;
      this.stream = stream;
      stream.once("error", () => {});
      const resource = createAudioResource(stream, { inputType: StreamType.Raw });
      this.player.play(resource);
      this.player.on(AudioPlayerStatus.Idle, function ended(before) {
        if (before.resource !== resource) return;
        this.off(AudioPlayerStatus.Idle, ended);
        done();
      });
    });
  }

  pause() { this.player.pause(true); }
  resume() { this.player.unpause(); }
  stop() { this.stream?.destroy(); this.stream = null; this.player.stop(true); this.done?.(); this.done = null; }
}
