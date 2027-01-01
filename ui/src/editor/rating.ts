// editor-rating.js: how close a recording is to the clip (SPEC C35), fetched when the first recording begins.
import { closeness } from "./closeness";

(window as Window & { __snappyRating?: typeof closeness }).__snappyRating = closeness;
