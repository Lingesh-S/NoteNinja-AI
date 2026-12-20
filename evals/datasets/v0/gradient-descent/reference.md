# ML: gradient descent

## The problem
- model has weights; loss function = how wrong the predictions are on the training data
- training = find the weights with the smallest loss
- no closed form for real models -> search step by step
- each step makes the loss a bit smaller; thousands of steps -> useful weights

## Gradient
- gradient = vector of partial derivatives of the loss w.r.t. every weight
- points where the loss increases fastest -> step the other way (negative gradient)

## Update rule
- w_new = w_old - eta * gradient
- eta = learning rate, sets the step size; most important hyperparameter

## Worked example: loss w^2
- gradient 2w, minimum at 0; start w = 3, eta = 0.1
- step = 0.1 * 6 = 0.6 -> w = 2.4, then 1.92; each step multiplies w by 0.8 -> shrinks to 0
- eta = 1.1: 3 -> -3.6; each step multiplies w by -1.2 -> flips sign and grows = divergence

## Choosing the learning rate
- too large: overshoots the minimum, loss bounces or grows -> training diverges
- too small: stable but painfully slow
- plot the loss curve: shoots up / NaN = too high, creeps down slowly = too low
- search: try lrs a factor of 10 apart (0.1, 0.01, 0.001), keep the largest whose loss falls steadily

## Batch, SGD, mini-batch
- batch GD: gradient over the whole training set every step -> accurate but expensive, too slow for millions of examples
- SGD: one training example per step -> noisy but cheap; noise can shake the weights out of shallow local minima and saddle points
- mini-batch: small batch per step, typically 32-256; stable enough, fits GPUs (whole batch in parallel)
- bigger batch -> smoother gradients, more memory; often scale the lr up with the batch size
- epoch = one full pass over the training data
- e.g. 10,000 examples, batch size 100 -> 100 steps per epoch

## Shape of the loss
- convex (e.g. linear regression with squared error): one bowl, any local minimum is the global minimum
- neural nets: non-convex, many local minima, flat regions, saddle points
- high dimensions: saddle points worse than bad local minima (gradient ~ 0 -> training crawls)

## Initialisation
- different starting weights -> different minima
- random init, small values scaled to the layer size
- same start value for every weight -> same gradients, units stay identical forever = symmetry problem; random init breaks the symmetry

## Momentum
- plain GD zig zags in a long narrow valley
- keeps a velocity = exponentially decaying average of past gradients
- beta usually 0.9
- consistent directions build speed, flipping ones cancel -> smoother and faster

## Learning rate schedules
- lower the lr as training goes on: step decay (divide by 10 every few epochs), cosine decay
- warmup: ramp the lr up from a small value at the start so the first steps don't blow up

## Adam
- two running averages per weight: mean of gradients (like momentum) and mean of squared gradients
- own adaptive step size per weight: large noisy gradients -> smaller steps, small gradients -> larger steps
- defaults: lr 0.001, beta1 0.9, beta2 0.999
- advice: start with Adam + defaults; plain SGD + momentum only once there's time to tune it

## Practical tips
- scale features: ranges 0-1 vs 0-100000 -> long stretched ellipse, zig zag
- standardise to zero mean, unit variance -> rounder surface, much faster training
- early stopping: watch the validation loss; stop when it stops improving for several epochs while the training loss keeps falling (overfitting)

## Gradient clipping
- exploding gradients (e.g. recurrent nets): one huge step can wreck the weights
- clip = rescale the gradient when its norm is above a threshold (e.g. 1)
- same direction, only the length changes

## Next week
- backpropagation: computing the gradients efficiently
