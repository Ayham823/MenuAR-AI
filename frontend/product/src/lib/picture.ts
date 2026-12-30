/** The server also gives a restaurant's pictures 400 and 800 pixels wide. Demo files and new photos have one size. */
const SERVED = /\/images\/[0-9a-f]{32}$/;
export const isServed = (url: string) => SERVED.test(url);
export const small = (url: string) => (isServed(url) ? `${url}?w=400` : url);
/** Lets the browser choose. `sizes` is how wide the picture is shown. */
export const sized = (url: string, sizes: string) => (isServed(url) ? { src: `${url}?w=800`, srcSet: `${url}?w=400 400w, ${url}?w=800 800w, ${url} 1600w`, sizes } : { src: url });
