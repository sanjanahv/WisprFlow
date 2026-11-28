# Privacy and limitations

The default demo contains synthetic files only. It cannot inspect the host computer's Downloads folder. Microphone audio is sent to the same FlowFiles backend; in local Docker mode that backend is local, while a future hosted deployment would receive it over HTTPS. Audio is not logged and its temporary file is deleted after transcription.

No telemetry or third-party AI provider is enabled. Browser speech synthesis, if later enabled, may depend on the operating system's voice provider. Users should not upload personal data to a public demo.

Current limitations: TXT extraction only, no visual object recognition, neural embeddings not enabled, and local Whisper is optional rather than bundled in the lightweight image. These states are displayed as capabilities rather than hidden.
